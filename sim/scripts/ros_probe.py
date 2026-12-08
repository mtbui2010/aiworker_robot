#!/usr/bin/env python3
"""Look at a running sim's ROS side from outside, like `ros2 topic list/hz` but against the profile's contract (rule R14).

Run it with the ROS release sourced, in the sim's own isolated domain, after `make run SIM=mujoco` (docs/real_robot.md):
  ROS_DOMAIN_ID=41 ROS_LOCALHOST_ONLY=1 PYTHONPATH=<aiworker_robot>:<robot_body> python3 sim/scripts/ros_probe.py --profile ffw_bg2
  ... --move arm_l_controller:arm_l_joint1=0.3     also sends one joint_trajectory and shows the joint moving
It refuses the real robot's domain or a Zenoh setting (robot_body's assert_isolated), subscribes to EVERY topic the profile promises,
counts messages for --seconds, and prints one line per topic plus a verdict. Exit 0 only when every promised topic sent something.
"""
import argparse
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # the repo root, for the aiworker_robot package


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--profile', default='ffw_bg2', help='profile/<name>.yaml whose contract is checked')
    parser.add_argument('--seconds', type=float, default=6.0, help='how long to count messages of each topic')
    parser.add_argument('--move', default=None, metavar='CONTROLLER:JOINT=VALUE',
                        help='also publish one joint_trajectory of one joint and show the joint state before and after')
    return parser.parse_args(argv)


def counts_of(node, topics, seconds):
    """{topic: (messages, rate in Hz)} of every topic in `topics` ({topic: type}) over `seconds`."""
    import rclpy  # noqa: PLC0415  (only a probe with ROS sourced gets here)
    from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy  # noqa: PLC0415
    from robot_body.simros.transport import load_message_class  # noqa: PLC0415
    seen = {topic: 0 for topic in topics}
    for topic, msg_type in topics.items():
        retained = msg_type == 'std_msgs/msg/String'  # the estop topic is retained: ask for its last message too
        qos = QoSProfile(depth=10, reliability=ReliabilityPolicy.RELIABLE,
                         durability=DurabilityPolicy.TRANSIENT_LOCAL if retained else DurabilityPolicy.VOLATILE)
        node.create_subscription(load_message_class(msg_type), topic, lambda msg, name=topic: seen.__setitem__(name, seen[name] + 1), qos,
                                 raw=True)  # raw: count the bytes, do not turn each picture into python objects (that would slow the count)
    start = time.monotonic()
    while time.monotonic() - start < seconds:
        rclpy.spin_once(node, timeout_sec=0.1)
    elapsed = time.monotonic() - start
    return {topic: (count, count / elapsed) for topic, count in seen.items()}


def move_and_show(node, joint_name, controller, value):
    """Publish one trajectory to the controller's topic; (position before, position after 4 s) of the joint, from /joint_states."""
    import rclpy  # noqa: PLC0415
    from builtin_interfaces.msg import Duration  # noqa: PLC0415
    from sensor_msgs.msg import JointState  # noqa: PLC0415
    from trajectory_msgs.msg import JointTrajectory, JointTrajectoryPoint  # noqa: PLC0415
    last = {}
    node.create_subscription(JointState, '/joint_states', lambda msg: last.update(zip(msg.name, msg.position)), 10)
    publisher = node.create_publisher(JointTrajectory, '/%s/joint_trajectory' % controller, 10)

    def spin(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            rclpy.spin_once(node, timeout_sec=0.1)

    spin(1.5)  # discovery of the publisher and the first joint state
    before = last.get(joint_name)
    message = JointTrajectory(joint_names=[joint_name], points=[JointTrajectoryPoint(positions=[value], time_from_start=Duration(sec=1))])
    publisher.publish(message)
    spin(4.0)
    return before, last.get(joint_name)


def main(argv=None):
    args = parse_args(argv)
    from robot_body.simros import assert_isolated, expected_topics  # noqa: PLC0415

    from aiworker_robot import profile as facts  # noqa: PLC0415
    assert_isolated(os.environ)  # never the real robot's domain, never a Zenoh setting
    promised = expected_topics(facts.load_body(args.profile))
    import rclpy  # noqa: PLC0415
    rclpy.init()
    node = rclpy.create_node('aiworker_ros_probe')
    print('domain %s, profile %s: %d topics promised' % (os.environ.get('ROS_DOMAIN_ID'), args.profile, len(promised)))
    results = counts_of(node, promised, args.seconds)
    silent = [topic for topic, (count, _rate) in results.items() if count == 0]
    for topic, (count, rate) in sorted(results.items()):
        print('%-4s %-62s %-36s %5d msgs %7.1f Hz' % ('OK' if count else 'SILENT', topic, promised[topic], count, rate))
    from robot_body.simros import expected_commands  # noqa: PLC0415
    allowed = {*promised, *expected_commands(facts.load_body(args.profile)), '/rosout', '/parameter_events'}
    extra = sorted(topic for topic, _types in node.get_topic_names_and_types() if topic not in allowed)
    print('topics in the domain that the profile does not promise: %s' % (extra or 'none'))  # e.g. an old /aiworker/<cam>/image_raw
    if args.move:
        target, value = args.move.split('=')
        controller, joint = target.split(':')
        before, after = move_and_show(node, joint, controller, float(value))
        print('move %s -> %s: before %s, after %s' % (joint, value, before, after))
    node.destroy_node()
    rclpy.shutdown()
    print('verdict: %s' % ('every promised topic sent' if not silent else 'SILENT: ' + ', '.join(silent)))
    return 1 if silent else 0


if __name__ == '__main__':
    sys.exit(main())
