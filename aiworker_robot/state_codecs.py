"""Decoders of the read-only state topics of the real robot (named by configs/site_connections.yaml, run by robot_agent's topic agent).

Each takes one ROS message and returns a small JSON-friendly dict with `isdone: True`. They only read attributes, so they need no
rclpy and are tested with plain objects. A scan is summarised (its 360 ranges are not copied), a joint state is passed as it is.
"""
import json
import math


def _floats(values):
    """A ROS array (tuple, list or numpy) as a list of Python floats."""
    return [float(value) for value in values]


def decode_joint_states(msg):
    """sensor_msgs/JointState -> joint names with their positions (rad, lift m) and, when sent, velocities."""
    return {'name': list(msg.name), 'position': _floats(msg.position), 'velocity': _floats(msg.velocity), 'isdone': True}


def _yaw(orientation):
    """The heading (rad) of a quaternion that is turned around z only (a planar base)."""
    return math.atan2(2.0 * (orientation.w * orientation.z + orientation.x * orientation.y),
                      1.0 - 2.0 * (orientation.y ** 2 + orientation.z ** 2))


def decode_odom(msg):
    """nav_msgs/Odometry -> the base pose x, y (m), yaw (rad) and its speeds v (m/s) and w (rad/s)."""
    pose = msg.pose.pose
    return {'x': float(pose.position.x), 'y': float(pose.position.y), 'yaw': _yaw(pose.orientation),
            'v': float(msg.twist.twist.linear.x), 'w': float(msg.twist.twist.angular.z), 'isdone': True}


def decode_scan(msg):
    """sensor_msgs/LaserScan -> how many rays, the angle span, the range limits and the nearest valid range (m)."""
    valid = [float(r) for r in msg.ranges if math.isfinite(r) and msg.range_min <= r <= msg.range_max]  # inf and nan = no echo
    return {'n': len(msg.ranges), 'angle_min': float(msg.angle_min), 'angle_max': float(msg.angle_max),
            'range_min': float(msg.range_min), 'range_max': float(msg.range_max),
            'nearest_m': min(valid) if valid else None, 'isdone': True}


def decode_estop(msg):
    """std_msgs/String of the agent's e-stop topic ({"estopped": bool}) -> that flag; any other text is kept as `raw`."""
    try:
        state = json.loads(msg.data)
    except ValueError:
        state = None
    if isinstance(state, dict) and 'estopped' in state:
        return {'estopped': bool(state['estopped']), 'isdone': True}
    return {'raw': str(msg.data), 'isdone': True}
