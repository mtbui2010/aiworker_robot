"""Ros2Link: the real RosLink. rclpy is imported only when the link is opened, so this module loads anywhere.

Reads `/joint_states` (sensor_msgs/JointState) and sends control_msgs/action/FollowJointTrajectory goals to
`/<controller>/follow_joint_trajectory` (result + cancel). The ROS environment (RMW, domain id, Zenoh router) is
the process environment's business, never set here.

NOT exercised against a robot or against rclpy in this repo's tests (rclpy is not installed in the test python):
only the goal builder below is. Opening this link in a test would reach a robot network, so no test does.
"""
import math
import threading
import time

from .link import ABORTED, CANCELED, REJECTED, SUCCEEDED, Goal, GoalOutcome, LinkError, RosLink, Sample

JOINT_STATES_TOPIC = '/joint_states'
NODE_NAME = 'aiworker_real_link'
SERVER_WAIT_S = 1.0  # how long a send waits for the controller's action server to show up
NANOSECONDS = 10 ** 9
# action_msgs/GoalStatus values (stable constants of the message definition)
STATUS_SUCCEEDED, STATUS_CANCELED = 4, 5
SUCCESSFUL = 0  # FollowJointTrajectory.Result.SUCCESSFUL


def action_name(controller):
    """The FollowJointTrajectory action of a joint_trajectory_controller."""
    return '/%s/follow_joint_trajectory' % controller


def goal_fields(joints, points):
    """(joint names, [(positions in joint order, sec, nanosec)]) of a trajectory; ValueError when it is unsafe.

    Every point must give every joint a finite position and a finite time above 0."""
    names = list(joints)
    rows = []
    for point in points:
        if set(point.positions) != set(names):
            raise ValueError('a trajectory point must name exactly the joints %s' % names)
        values = [float(point.positions[name]) for name in names]
        if not all(math.isfinite(value) for value in values):
            raise ValueError('a trajectory position is not finite')
        if not math.isfinite(point.time_s) or point.time_s <= 0:
            raise ValueError('a trajectory time must be finite and above 0, got %r' % (point.time_s,))
        seconds, nanoseconds = divmod(int(round(point.time_s * NANOSECONDS)), NANOSECONDS)
        rows.append((values, seconds, nanoseconds))
    if not rows:
        raise ValueError('a trajectory needs at least one point')
    return names, rows


class _Ros2Goal(Goal):
    """A goal in flight: ROS calls back into `_accepted` and `_finished` from the executor thread."""

    def __init__(self):
        self._ended = threading.Event()
        self._outcome = None
        self._handle = None
        self._cancel_wanted = False
        self._lock = threading.Lock()

    def end(self, status, message=''):
        """End the goal (the first ending stays)."""
        if self._outcome is None:
            self._outcome = GoalOutcome(status, message)
            self._ended.set()

    def wait(self, timeout_s):
        return self._outcome if self._ended.wait(timeout_s) else None

    def cancel(self):
        with self._lock:
            self._cancel_wanted = True  # a cancel before the controller accepted is sent once it did
            handle = self._handle
        if handle is not None:
            handle.cancel_goal_async()

    def _accepted(self, future):
        """The controller's answer to the goal: accepted (then wait for its result) or refused."""
        try:
            handle = future.result()
        except Exception as err:  # noqa: BLE001  (the executor must not die of one goal)
            self.end(ABORTED, 'goal not sent: %r' % (err,))
            return
        if not handle.accepted:
            self.end(REJECTED, 'the controller refused the goal')
            return
        with self._lock:
            self._handle = handle
            cancel_now = self._cancel_wanted
        if cancel_now:
            handle.cancel_goal_async()
        handle.get_result_async().add_done_callback(self._finished)

    def _finished(self, future):
        try:
            reply = future.result()
        except Exception as err:  # noqa: BLE001
            self.end(ABORTED, 'no result: %r' % (err,))
            return
        error = reply.result.error_code
        if reply.status == STATUS_SUCCEEDED and error == SUCCESSFUL:
            self.end(SUCCEEDED)
        elif reply.status == STATUS_CANCELED:
            self.end(CANCELED, 'cancelled')
        else:
            self.end(ABORTED, 'status %s, error %s: %s' % (reply.status, error, reply.result.error_string))


class Ros2Link(RosLink):
    """`controllers` = {controller: [joint, ...]} from the profile (one action client each)."""

    HARDWARE = True  # the robot's own controllers: an assumed finger angle is not sent unless the profile allows it

    def __init__(self, controllers, joint_states_topic=JOINT_STATES_TOPIC, server_wait_s=SERVER_WAIT_S):
        self.controllers = dict(controllers)
        self.topic, self.server_wait_s = joint_states_topic, server_wait_s
        self._rclpy = self._node = self._executor = self._thread = None
        self._clients, self._goals = {}, []
        self._sample, self._lock = None, threading.Lock()
        self._we_started_rclpy = False

    def open(self):
        if self._node is not None:
            return
        try:  # lazy: the module loads without ROS, only this call needs it
            import rclpy  # noqa: PLC0415
            from control_msgs.action import FollowJointTrajectory  # noqa: PLC0415
            from rclpy.action import ActionClient  # noqa: PLC0415
            from rclpy.executors import MultiThreadedExecutor  # noqa: PLC0415
            from rclpy.qos import qos_profile_sensor_data  # noqa: PLC0415
            from sensor_msgs.msg import JointState  # noqa: PLC0415
        except ImportError as err:
            raise LinkError('rclpy and the ROS 2 message packages are needed for the real robot link: %s' % err) from err
        self._rclpy, self._action = rclpy, FollowJointTrajectory
        if not rclpy.ok():
            rclpy.init()
            self._we_started_rclpy = True
        self._node = rclpy.create_node(NODE_NAME)
        # best effort matches a reliable or a best-effort publisher
        self._node.create_subscription(JointState, self.topic, self._on_joint_state, qos_profile_sensor_data)
        self._clients = {name: ActionClient(self._node, FollowJointTrajectory, action_name(name))
                         for name in self.controllers}
        self._executor = MultiThreadedExecutor()
        self._executor.add_node(self._node)
        self._thread = threading.Thread(target=self._executor.spin, daemon=True, name='ros2-link')
        self._thread.start()

    def close(self):
        if self._node is None:
            return
        self.cancel_all()
        self._executor.shutdown()
        self._node.destroy_node()
        if self._we_started_rclpy:
            self._rclpy.shutdown()
        self._node = None

    def now(self):
        return time.monotonic()

    def connected(self):
        return self._node is not None and all(client.server_is_ready() for client in self._clients.values())

    def sample(self):
        with self._lock:
            return self._sample

    def _on_joint_state(self, message):
        """Keep the newest reading with the time it ARRIVED (the robot's clock is not ours)."""
        positions = dict(zip(message.name, message.position))
        with self._lock:
            self._sample = Sample(positions, self.now())

    def send_trajectory(self, controller, joints, points):
        if self._node is None:
            raise LinkError('the ROS link is not open')
        try:
            names, rows = goal_fields(joints, points)
        except ValueError as err:
            raise LinkError('trajectory refused before sending: %s' % err) from err
        client = self._clients.get(controller)
        if client is None:
            raise LinkError('no controller named %r' % controller)
        if not client.wait_for_server(timeout_sec=self.server_wait_s):
            raise LinkError('the action server of %s does not answer' % controller)
        goal = self._action.Goal()
        goal.trajectory = self._trajectory(names, rows)
        handle = _Ros2Goal()
        self._goals = [old for old in self._goals if old._outcome is None] + [handle]  # forget the ended ones
        client.send_goal_async(goal).add_done_callback(handle._accepted)
        return handle

    def _trajectory(self, names, rows):
        """The trajectory_msgs/JointTrajectory of the goal fields."""
        from builtin_interfaces.msg import Duration  # noqa: PLC0415
        from trajectory_msgs.msg import JointTrajectory, JointTrajectoryPoint  # noqa: PLC0415
        trajectory = JointTrajectory()
        trajectory.joint_names = names
        for values, seconds, nanoseconds in rows:
            point = JointTrajectoryPoint()
            point.positions = values
            point.time_from_start = Duration(sec=seconds, nanosec=nanoseconds)
            trajectory.points.append(point)
        return trajectory

    def cancel_all(self):
        for goal in list(self._goals):
            goal.cancel()
