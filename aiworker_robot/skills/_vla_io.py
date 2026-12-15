"""The robot side of `vla_bin`: camera frames and joint state in, joint targets out.

Frames come from ROS 2 `CompressedImage` topics (rclpy, in the container of the real robot service) and are prepared exactly as the
export of the training data prepared them: the head resized to 848x480, each wrist turned 90 deg counter-clockwise (`np.rot90`, as
robot_teleop's `rotate_image`), RGB order. The joint state and the commands go through the real motion service (MotionClient), so
its safety layer (armed, step limit, speed cap, e-stop) stays between the policy and the arms.
"""
import threading
import time

import numpy as np

from ._motion_client import MotionClient, finger_angle

ARM_NAMES = ['arm_l_joint%d' % i for i in range(1, 8)] + ['arm_r_joint%d' % i for i in range(1, 8)]
GRIPPER_JOINTS = {'left': 'gripper_l_joint1', 'right': 'gripper_r_joint1'}
HEAD_SIZE = (848, 480)  # (width, height) of the head frames of the training data
RECORDED_HEAD_SIZE = (672, 376)  # what the recorder stored (raw/*/head/*.jpg); the export enlarged it to HEAD_SIZE
RECORDED_WRIST_SIZE = (424, 240)  # what the recorder stored for a wrist; the export turned it and enlarged it to WRIST_SIZE
WRIST_SIZE = (480, 640)  # (width, height) of a wrist frame of the training data, after the turn
WRIST_TURN_DEG = 90  # counter-clockwise, as in the manifest sg2_bin_v3 `rotate`
FRAME_MAX_AGE_S = 1.0  # a camera frame older than this is not shown to the policy
STARTUP_WAIT_S = 8.0  # the first frame of a topic may take this long (discovery through the Zenoh router)
GRIPPER_STEP_M = 0.005  # a gripper is sent a new width only when it differs from the last one by this much


def width_from_angle(angle):
    """The gripper opening (m) that a finger joint value stands for: the inverse of `finger_angle` (a straight line)."""
    low, high = finger_angle(0.0), finger_angle(0.1)  # joint value at 0 mm and at 100 mm
    return 0.1 * (angle - low) / (high - low)


def split_action(action, names):
    """({arm joint: target rad} of the 14 arm joints, {side: finger joint value}) from a 16-D action in the order `names`."""
    values = dict(zip(names, (float(v) for v in action)))
    arms = {name: values[name] for name in ARM_NAMES}
    grippers = {side: values[joint] for side, joint in GRIPPER_JOINTS.items()}
    return arms, grippers


class GripperGate:
    """Says whether a gripper needs a new command: only the first one and a change of at least GRIPPER_STEP_M."""

    def __init__(self):
        self.last = {}

    def wanted(self, side, width_m):
        before = self.last.get(side)
        if before is not None and abs(width_m - before) < GRIPPER_STEP_M:
            return False
        self.last[side] = width_m
        return True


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

    def __init__(self, topics):
        import rclpy  # noqa: PLC0415  (only the real robot's container has it)
        from rclpy.qos import qos_profile_sensor_data  # noqa: PLC0415
        from sensor_msgs.msg import CompressedImage  # noqa: PLC0415
        self._rclpy = rclpy
        if not rclpy.ok():
            rclpy.init()
        self._node = rclpy.create_node('vla_bin_cameras')
        self._latest = {}
        self._warm = False  # True once a frame came: later reads do not wait
        self._lock = threading.Lock()
        for name, topic in topics.items():
            self._node.create_subscription(CompressedImage, topic, self._remember(name), qos_profile_sensor_data)
        self._thread = threading.Thread(target=self._spin, daemon=True)
        self._thread.start()

    def _remember(self, name):
        def callback(message):
            with self._lock:
                self._latest[name] = (time.monotonic(), bytes(message.data))
        return callback

    def _spin(self):
        while self._rclpy.ok():
            self._rclpy.spin_once(self._node, timeout_sec=0.1)

    def newest(self, name):
        """Payload of the newest frame of a camera; LookupError when none came or it is too old."""
        deadline = time.monotonic() + (0.0 if self._warm else STARTUP_WAIT_S)  # the first frame needs the discovery
        while True:
            with self._lock:
                seen = self._latest.get(name)
            if seen is not None or time.monotonic() >= deadline:
                break
            time.sleep(0.1)
        self._warm = seen is not None or self._warm
        if seen is None or time.monotonic() - seen[0] > FRAME_MAX_AGE_S:
            raise LookupError('no recent frame from camera %s (topic silent for more than %g s)' % (name, FRAME_MAX_AGE_S))
        return seen[1]

    def close(self):
        self._node.destroy_node()


class RosIO:
    """What `vla_bin` needs of the robot: read_state(), read() and send(action)."""

    def __init__(self, topics, names, speed_scale=1.0, client=None, feed=None):
        self.names = list(names)
        self.client = client or MotionClient()
        self.feed = feed or CameraFeed(topics)
        self.speed_scale = speed_scale
        self.gate = GripperGate()

    def read_state(self):
        """The 16 joint values in the order of the training data (the grippers as finger joint values)."""
        state = self.client.joint_state()
        missing = [name for name in self.names if name not in state]
        if missing:
            raise LookupError('joint state has no %s' % ', '.join(missing))
        return np.array([state[name] for name in self.names], dtype=np.float32)

    def read(self):
        raw = {name: decode_compressed(self.feed.newest(name)) for name in ('head', 'wrist_l', 'wrist_r')}
        frames = {'head': prepare_head(raw['head']), 'wrist_l': prepare_wrist(raw['wrist_l']),
                  'wrist_r': prepare_wrist(raw['wrist_r'])}
        return {'images': frames, 'state': self.read_state()}

    def send(self, action):
        """One tick: the arm targets as one move, then a gripper move when its width changed enough. The service judges each."""
        arms, grippers = split_action(action, self.names)
        reply = self.client.move_joints(arms, self.speed_scale)
        if not reply['success']:
            raise RuntimeError('the robot refused the arm move (%s): %s' % (reply['status'], reply['message']))
        for side, angle in grippers.items():
            width = min(max(width_from_angle(angle), 0.0), 0.1)
            if self.gate.wanted(side, width):
                reply = self.client.move_gripper(side, width, self.speed_scale)
                if not reply['success']:
                    raise RuntimeError('the robot refused the %s gripper move (%s): %s' % (side, reply['status'], reply['message']))
