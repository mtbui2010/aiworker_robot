"""The ROS message side of the base of Ros2Link: what /odom and /scan carry as the service's BaseState and BaseScan, and the Twist.

Pure functions on plain attribute access (no rclpy import), so that they are tested with stand-in messages. NOT run against the
robot: the topics are the ones of docs/slam_navigation.md (`/cmd_vel` Twist, `/odom` nav_msgs/Odometry, `/scan`
sensor_msgs/LaserScan in base_link), read from ROBOTIS's code, never seen on the robot.
"""
import math

from .base import BaseScan, BaseState

CMD_VEL_TOPIC = '/cmd_vel'  # geometry_msgs/Twist, the one writer is the base service (docs/slam_navigation.md, one-writer rule)
ODOM_TOPIC = '/odom'  # nav_msgs/Odometry from the swerve controller (frame odom, child base_link)
SCAN_TOPIC = '/scan'  # sensor_msgs/LaserScan, the merger's output in base_link
PUBLISH_S = 0.05  # cmd_vel is repeated at 20 Hz while a command lasts: the controller times out on silence


def twist_values(vx, vy, wz):
    """((linear x, y, z), (angular x, y, z)) of a planar velocity."""
    return (float(vx), float(vy), 0.0), (0.0, 0.0, float(wz))


def yaw_of(quaternion):
    """The yaw (rad) of a quaternion with x, y, z, w attributes."""
    return math.atan2(2.0 * (quaternion.w * quaternion.z + quaternion.x * quaternion.y),
                      1.0 - 2.0 * (quaternion.y ** 2 + quaternion.z ** 2))


def state_from_odometry(message, stamp):
    """The BaseState of a nav_msgs/Odometry that ARRIVED at `stamp` (the robot's clock is not ours). The twist is in the child frame."""
    pose, twist = message.pose.pose, message.twist.twist
    return BaseState(float(pose.position.x), float(pose.position.y), yaw_of(pose.orientation),
                     float(twist.linear.x), float(twist.linear.y), float(twist.angular.z), stamp)


def scan_from_message(message, stamp):
    """The BaseScan of a sensor_msgs/LaserScan that arrived at `stamp`; a ray with no return (inf, nan, out of range) = range_max."""
    low, high = float(message.range_min), float(message.range_max)
    ranges = tuple(float(r) if math.isfinite(r) and low <= r < high else high for r in message.ranges)
    return BaseScan(ranges, stamp, float(message.angle_min), float(message.angle_increment), low, high,
                    message.header.frame_id or 'base_link')
