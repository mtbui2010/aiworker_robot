"""The robot side of `vla_bin`: camera frames and joint state in, joint targets out.

Inside the agent (a `node`) the frames come from its camera connections and the commands go out through its guarded `pub`
connections (site_connections.yaml); what has no connection, and a run without a node, uses its own rclpy node here.
AIWORKER_VLA_IO=rosio keeps the own rclpy node for everything.
Frames come from ROS 2 `CompressedImage` topics (rclpy, in the container of the real robot service) and are prepared exactly as the
export of the training data prepared them: the head resized to 848x480, each wrist turned 90 deg counter-clockwise (`np.rot90`, as
robot_teleop's `rotate_image`), RGB order. The joint state is read through the motion service (MotionClient). The commands are
published at the data's rate straight to the arm controllers' topics, like the teleop that recorded the data (a call that waits
for each target gave 1.6 commands a second instead of 15): the service's speed cap does not apply, so RosIO.send checks what it can.
"""
import os
import threading
import time

import numpy as np

from ..trajectory import fill_trajectory
from ._motion_client import motion

HEAD_SIZE = (848, 480)  # (width, height) of the head frames of the training data
RECORDED_HEAD_SIZE = (672, 376)  # what the recorder stored (raw/*/head/*.jpg); the export enlarged it to HEAD_SIZE
RECORDED_WRIST_SIZE = (424, 240)  # what the recorder stored for a wrist; the export turned it and enlarged it to WRIST_SIZE
WRIST_SIZE = (480, 640)  # (width, height) of a wrist frame of the training data, after the turn
WRIST_TURN_DEG = 90  # counter-clockwise, as in the manifest sg2_bin_v3 `rotate`
FRAME_MAX_AGE_S = 1.0  # a camera frame older than this is not shown to the policy
STARTUP_WAIT_S = 20.0  # the first frame of a topic may take this long (discovery through the Zenoh router; slower under load)
POINT_TIME_S = 0.1  # time_from_start of each command point: the same as the teleop that recorded the data
SAFETY_EVERY_S = 0.25  # how often send() asks the motion service whether it is armed and not stopped
SIDES = ('left', 'right')
IO_VARIABLE = 'AIWORKER_VLA_IO'  # `rosio` = never the agent's connections
SIDE_JOINTS = {side: ['arm_%s_joint%d' % (letter, i) for i in range(1, 8)] + ['gripper_%s_joint1' % letter]
               for side, letter in (('left', 'l'), ('right', 'r'))}
# the arm controllers listen to the leader broadcaster topics (read from the running robot 2026-12-16): a point of the 7 arm joints and the gripper
COMMAND_TOPICS = {side: '/leader/joint_trajectory_command_broadcaster_%s/joint_trajectory' % side for side in SIDES}
# follower joint limits [rad] of robot_teleop's profiles/robots/ffw_sg2.yaml (from the SG2 URDF); grippers 0 (open) to 1.1 (closed)
JOINT_LIMITS = {
    'arm_l_joint1': (-3.14, 3.14), 'arm_l_joint2': (0.0, 3.14), 'arm_l_joint3': (-3.14, 3.14), 'arm_l_joint4': (-2.9361, 1.0786),
    'arm_l_joint5': (-3.14, 3.14), 'arm_l_joint6': (-1.57, 1.57), 'arm_l_joint7': (-1.5804, 1.8201),
    'arm_r_joint1': (-3.14, 3.14), 'arm_r_joint2': (-3.14, 0.0), 'arm_r_joint3': (-3.14, 3.14), 'arm_r_joint4': (-2.9361, 1.0786),
    'arm_r_joint5': (-3.14, 3.14), 'arm_r_joint6': (-1.57, 1.57), 'arm_r_joint7': (-1.8201, 1.5804),
    'gripper_l_joint1': (0.0, 1.1), 'gripper_r_joint1': (0.0, 1.1),
}


def _resized(rgb, size):
    """`rgb` at `size` (width, height), INTER_AREA like the export; the same array when it has that size already."""
    import cv2  # noqa: PLC0415  (the robot's venv has it; tests skip without it)
    if (rgb.shape[1], rgb.shape[0]) == size:
        return rgb
    return cv2.resize(rgb, size, interpolation=cv2.INTER_AREA)


def prepare_head(rgb):
    """Head frame (H x W x 3, RGB) as the export made it: the stored 672x376 jpeg, resized to 848x480."""
    if (rgb.shape[1], rgb.shape[0]) == HEAD_SIZE:
        return rgb
    return _resized(_resized(rgb, RECORDED_HEAD_SIZE), HEAD_SIZE)


def prepare_wrist(rgb):
    """Wrist frame as the export made it: the stored 424x240 jpeg, turned (np.rot90), then resized to 480 wide x 640 high."""
    turned = np.ascontiguousarray(np.rot90(_resized(rgb, RECORDED_WRIST_SIZE), k=WRIST_TURN_DEG // 90))
    return _resized(turned, WRIST_SIZE)


def decode_compressed(data):
    """RGB uint8 array of a CompressedImage payload (jpeg or png, as ROS delivers it in BGR)."""
    import cv2  # noqa: PLC0415
    bgr = cv2.imdecode(np.frombuffer(bytes(data), np.uint8), cv2.IMREAD_COLOR)
    if bgr is None:
        raise ValueError('a camera frame could not be decoded')
    return cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)


class CameraFeed:
    """Keeps the newest CompressedImage of each topic (rclpy in a background thread)."""

    NODE_NAME = 'vla_bin_cameras'

    def __init__(self, topics):
        import rclpy  # noqa: PLC0415  (only the real robot's container has it)
        from rclpy.qos import qos_profile_sensor_data  # noqa: PLC0415
        from sensor_msgs.msg import CompressedImage  # noqa: PLC0415
        self._rclpy = rclpy
        if not rclpy.ok():
            rclpy.init()
        self._node = rclpy.create_node(self.NODE_NAME)
        self.topics = dict(topics)
        self._latest = {}
        self._raw = {}  # name -> (wall time of receipt, header stamp, payload), for a recorded episode
        self._warm = set()  # the cameras that gave a frame already: their later reads do not wait
        self._lock = threading.Lock()
        for name, topic in topics.items():
            self._node.create_subscription(CompressedImage, topic, self._remember(name), qos_profile_sensor_data)
        self._thread = threading.Thread(target=self._spin, daemon=True)
        self._thread.start()

    def _remember(self, name):
        def callback(message):
            data = bytes(message.data)
            header = getattr(message, 'header', None)
            stamp = header.stamp.sec + header.stamp.nanosec * 1e-9 if header else 0.0
            with self._lock:
                self._latest[name] = (time.monotonic(), data)
                self._raw[name] = (time.time(), stamp, data)
        return callback

    def _spin(self):
        while self._rclpy.ok():
            self._rclpy.spin_once(self._node, timeout_sec=0.1)

    def newest(self, name):
        """Payload of the newest frame of a camera; LookupError when none came or it is too old."""
        deadline = time.monotonic() + (0.0 if name in self._warm else STARTUP_WAIT_S)  # a camera's first frame needs the discovery
        while True:
            with self._lock:
                seen = self._latest.get(name)
            if seen is not None or time.monotonic() >= deadline:
                break
            time.sleep(0.1)
        if seen is not None:
            self._warm.add(name)
        if seen is None or time.monotonic() - seen[0] > FRAME_MAX_AGE_S:
            raise LookupError('no recent frame from camera %s (topic silent for more than %g s)' % (name, FRAME_MAX_AGE_S))
        return seen[1]

    def raw_frames(self):
        """{camera: (received, stamp, payload)} of the frames that are not older than FRAME_MAX_AGE_S."""
        with self._lock:
            seen = dict(self._raw)
        return {name: frame for name, frame in seen.items() if time.time() - frame[0] <= FRAME_MAX_AGE_S}

    def close(self):
        self._node.destroy_node()


class RecordFeed(CameraFeed):
    """A CameraFeed for the recorded episode, for cameras the run reads through the agent (decoded there, the payload is gone).

    It spins on its own executor: a second user of rclpy's global one would break the first."""

    NODE_NAME = 'vla_bin_record'

    def _spin(self):
        from rclpy.executors import SingleThreadedExecutor  # noqa: PLC0415
        executor = SingleThreadedExecutor()
        executor.add_node(self._node)
        while self._rclpy.ok():
            executor.spin_once(timeout_sec=0.1)


class RclpyPublisher:
    """Publishes one-point JointTrajectory commands on the topics the arm controllers listen to (rclpy)."""

    def __init__(self, topics):
        import rclpy  # noqa: PLC0415  (only the real robot's container has it)
        from rclpy.qos import QoSProfile, ReliabilityPolicy  # noqa: PLC0415
        from trajectory_msgs.msg import JointTrajectory  # noqa: PLC0415
        self._message = JointTrajectory
        if not rclpy.ok():
            rclpy.init()
        self._node = rclpy.create_node('vla_bin_commands')
        qos = QoSProfile(depth=10, reliability=ReliabilityPolicy.RELIABLE)  # the controllers subscribe reliable
        self._publishers = {side: self._node.create_publisher(JointTrajectory, topic, qos) for side, topic in topics.items()}

    point_time_s = POINT_TIME_S  # vla_bin's point=

    def publish(self, side, joints, positions):
        from builtin_interfaces.msg import Duration  # noqa: PLC0415
        from trajectory_msgs.msg import JointTrajectoryPoint  # noqa: PLC0415
        message = fill_trajectory(self._message(), JointTrajectoryPoint(), Duration, joints, positions, self.point_time_s)
        self._publishers[side].publish(message)

    def close(self):
        self._node.destroy_node()


def _agent(node, conn_type, topic):
    """The connection agent of `node` that has this direction and topic, else None."""
    for agent in list((getattr(node, 'agents', None) or {}).values()):
        if getattr(agent, 'conn_type', None) == conn_type and getattr(agent, 'conn_name', None) == topic:
            return agent
    return None


class AgentFeed:
    """Camera frames from robot_agent's camera connections; `rest` (a CameraFeed) serves the cameras without one."""

    def __init__(self, agents, rest=None):
        self.agents, self.rest = dict(agents), rest

    def frame(self, name):
        """RGB of the newest frame; LookupError when the connection's last one is too old."""
        agent = self.agents.get(name)
        if agent is None:
            return decode_compressed(self.rest.newest(name))
        if agent.rev_time is None or time.time() - agent.rev_time > FRAME_MAX_AGE_S:
            raise LookupError('no recent frame from camera %s (topic silent for more than %g s)' % (name, FRAME_MAX_AGE_S))
        image = (agent.rev_data or {}).get('im')
        if image is None:
            raise ValueError('a camera frame could not be decoded')
        return image

    def close(self):
        if self.rest:
            self.rest.close()


def agent_feed(node, topics, make_feed=None):
    """An AgentFeed for the cameras whose connection has delivered a frame, else None (then CameraFeed serves all).

    A camera with no connection on exactly its topic is read by its own subscription, never from another topic."""
    found = {name: agent for name, topic in topics.items()
             for agent in [_agent(node, 'sub', topic)] if agent is not None and agent.rev_time is not None}
    if not found:
        return None
    missing = {name: topic for name, topic in topics.items() if name not in found}
    if missing:
        print('vla_bin: cameras without a live connection, subscribed here: %s'
              % ', '.join('%s (%s)' % item for item in missing.items()), flush=True)
    return AgentFeed(found, (make_feed or CameraFeed)(missing) if missing else None)


class AgentPublisher:
    """The arm commands through the guarded `pub` connections of the site (guard `vla_arm`)."""

    point_time_s = POINT_TIME_S  # vla_bin's point=

    def __init__(self, agents):
        self.agents = dict(agents)

    def publish(self, side, joints, positions):
        reply = self.agents[side].send({'joint_names': list(joints), 'positions': [float(v) for v in positions],
                                        'time_s': self.point_time_s})
        if isinstance(reply, dict) and reply.get('isdone') is False:  # the e-stop gate or the guard sent nothing
            raise RuntimeError('the robot does not take commands now: %s' % reply.get('msg'))

    def publish_stop(self, side, joints, positions):
        """A point that only holds the arm where it is: a stop, so neither the e-stop gate nor the guard holds it back."""
        from robot_agent.connect import stop_gate  # noqa: PLC0415
        with stop_gate.stop_path():
            self.publish(side, joints, positions)

    def close(self):
        pass


def agent_publisher(node, command_topics):
    """An AgentPublisher when both arms have a guarded JointTrajectory connection, else None."""
    agents = {side: _agent(node, 'pub', topic) for side, topic in command_topics.items()}
    usable = all(agent is not None and getattr(agent, 'guard', None) is not None
                 and getattr(agent.data_interface, '__name__', '') == 'JointTrajectory' for agent in agents.values())
    if not usable:
        print('vla_bin: no guarded command connection for both arms, publishing here', flush=True)
        return None
    return AgentPublisher(agents)


class RosIO:
    """What `vla_bin` needs of the robot: read_state(), read(), send(action) and hold().

    send() publishes straight to the controllers' command topics, like the teleop that recorded the data, so it does NOT pass the
    motion service's speed cap or step limit: this class checks what it can (the service is armed and not stopped, values are
    numbers, every value inside the joint limits) and `vla_bin` limits the speed and the jump before it calls send().
    """

    def __init__(self, topics, names, client=None, feed=None, publisher=None, command_topics=None, node=None):
        self.names = list(names)
        self.topics = dict(topics)
        self._raw_feeds = None  # the feeds that hold the payloads of the cameras, made for the first recorded episode
        self.client = client or motion(node)
        if node is not None and os.environ.get(IO_VARIABLE, '').strip().lower() != 'rosio':
            feed = feed or agent_feed(node, topics)
            publisher = publisher or agent_publisher(node, command_topics or COMMAND_TOPICS)
        self.feed = feed or CameraFeed(topics)
        self.publisher = publisher or RclpyPublisher(command_topics or COMMAND_TOPICS)
        self.safety_every_s = SAFETY_EVERY_S
        self._safety_at = None

    def read_state(self):
        """The 16 joint values in the order of the training data (the grippers as finger joint values)."""
        state = self.client.joint_state()
        missing = [name for name in self.names if name not in state]
        if missing:
            raise LookupError('joint state has no %s' % ', '.join(missing))
        return np.array([state[name] for name in self.names], dtype=np.float32)

    def start_raw(self):
        """Have the camera payloads at hand and wait for one of each camera; LookupError when a camera stays silent."""
        if self._raw_feeds is None:
            own = next((f for f in (self.feed, getattr(self.feed, 'rest', None)) if isinstance(f, CameraFeed)), None)
            missing = {name: topic for name, topic in self.topics.items() if own is None or name not in own.topics}
            self._raw_feeds = [f for f in (own, RecordFeed(missing) if missing else None) if f]
        deadline = time.monotonic() + STARTUP_WAIT_S
        while set(self.topics) - set(self.raw_frames()):
            if time.monotonic() >= deadline:
                raise LookupError('no recent frame from camera %s' % ', '.join(sorted(set(self.topics) - set(self.raw_frames()))))
            time.sleep(0.1)

    def raw_frames(self):
        """{camera: (received, stamp, compressed payload as received)}."""
        frames = {}
        for feed in self._raw_feeds or []:
            frames.update(feed.raw_frames())
        return frames

    def read_joints(self):
        """{joint: rad} of every joint, lift and head included."""
        return self.client.joint_state()

    def read(self):
        frame = getattr(self.feed, 'frame', None) or (lambda name: decode_compressed(self.feed.newest(name)))
        raw = {name: frame(name) for name in ('head', 'wrist_l', 'wrist_r')}
        frames = {'head': prepare_head(raw['head']), 'wrist_l': prepare_wrist(raw['wrist_l']),
                  'wrist_r': prepare_wrist(raw['wrist_r'])}
        return {'images': frames, 'state': self.read_state()}

    def check_service(self):
        """RuntimeError unless the motion service is armed, not stopped, fresh and linked; looked at every `safety_every_s`."""
        now = time.monotonic()
        if self._safety_at is not None and now - self._safety_at < self.safety_every_s:
            return
        status = self.client.fetch('/safety', None, ('armed', 'estopped', 'stale', 'link'))
        problems = [text for bad, text in ((not status['armed'], 'not armed'), (status['estopped'], 'emergency stop'),
                                           (status['stale'], 'joint state is stale'), (status['link'] != 'ok', 'link %s' % status['link']))
                    if bad]
        if problems:
            raise RuntimeError('the robot does not take commands now: ' + ', '.join(problems))
        self._safety_at = now

    def send(self, action):
        """One tick: each arm gets one point (its 7 joints and its gripper), cut to the joint limits."""
        values = dict(zip(self.names, (float(v) for v in action)))
        broken = [name for name, value in values.items() if not np.isfinite(value)]
        if broken:  # NaN passes a min / max cut: none of the command is sent
            raise RuntimeError('the command is not a number for %s' % ', '.join(broken))
        self.check_service()
        for side in SIDES:
            joints = SIDE_JOINTS[side]
            low_high = [JOINT_LIMITS[joint] for joint in joints]
            self.publisher.publish(side, joints, [min(max(values[joint], lo), hi) for joint, (lo, hi) in zip(joints, low_high)])

    def hold(self, times=5, pause_s=0.04):
        """Command the arms to where they are now (as measured, not cut), a few times: a stop that leaves nothing to finish."""
        here = dict(zip(self.names, (float(v) for v in self.read_state())))
        publish = getattr(self.publisher, 'publish_stop', self.publisher.publish)  # a hold is a stop: it always goes out
        for _ in range(times):
            for side in SIDES:
                joints = SIDE_JOINTS[side]
                publish(side, joints, [here[joint] for joint in joints])
            time.sleep(pause_s)
