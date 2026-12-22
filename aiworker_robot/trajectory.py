"""The one builder of a one-point `trajectory_msgs/JointTrajectory`, and the encoder a `pub` connection names.

data = {'joint_names': [...], 'positions': [...], 'time_s': seconds to get there (optional)}
The header stays empty: a controller starts the point when it arrives.
"""
import math

DEFAULT_TIME_S = 0.5  # the motion service's own shortest trajectory (SafetyConfig.min_duration_s)


def fill_trajectory(message, point, duration_type, joints, positions, time_s):
    """Put `joints` and one `point` of `positions` due after `time_s` into `message`."""
    seconds = int(math.floor(time_s))
    point.positions = [float(value) for value in positions]
    point.time_from_start = duration_type(sec=seconds, nanosec=int(round((time_s - seconds) * 1e9)))
    message.joint_names = list(joints)
    message.points = [point]
    return message


def encode_joint_trajectory(data, msg):
    """`encode_func` of a JointTrajectory connection: connections.json `aiworker_robot.trajectory:encode_joint_trajectory`."""
    from builtin_interfaces.msg import Duration  # noqa: PLC0415  (ROS only where a message is made)
    from trajectory_msgs.msg import JointTrajectoryPoint  # noqa: PLC0415

    return fill_trajectory(msg, JointTrajectoryPoint(), Duration, data['joint_names'], data['positions'],
                           data.get('time_s', DEFAULT_TIME_S))
