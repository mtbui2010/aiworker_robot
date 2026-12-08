"""The base of Ros2Link (/cmd_vel out, /odom and /scan in) WITHOUT ROS: stand-in messages and a stand-in rclpy.

Ros2Link.open() imports rclpy and the message packages, which the test python has not (and a real open would reach a robot
network). So this file puts a small stand-in for them into sys.modules for the length of one test and checks what the link
publishes and how it reads the messages. It proves the logic (a command is repeated while it lasts, then zero; zero on stop and
on close; odometry and scan are converted); it does NOT prove that the real topics, types and QoS match the robot: that is only
known once the owner runs it on the robot (docs/real_robot.md, "The base").
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import math
import sys
import threading
import time
import types
import unittest
from types import SimpleNamespace as NS

from aiworker_robot.real import ros2_base
from aiworker_robot.real.link import BaseLink, LinkError
from aiworker_robot.real.ros2_link import Ros2Link


def quaternion(yaw):
    return NS(x=0.0, y=0.0, z=math.sin(yaw / 2), w=math.cos(yaw / 2))


class Messages(unittest.TestCase):
    def test_a_twist_is_planar(self):
        self.assertEqual(ros2_base.twist_values(0.1, -0.05, 0.2), ((0.1, -0.05, 0.0), (0.0, 0.0, 0.2)))

    def test_the_yaw_of_a_quaternion(self):
        for yaw in (0.0, 0.5, -1.2, 3.0):
            self.assertAlmostEqual(ros2_base.yaw_of(quaternion(yaw)), yaw)

    def test_an_odometry_message_becomes_a_base_state_stamped_when_it_arrived(self):
        message = NS(pose=NS(pose=NS(position=NS(x=1.0, y=2.0, z=0.0), orientation=quaternion(0.7))),
                     twist=NS(twist=NS(linear=NS(x=0.1, y=0.0, z=0.0), angular=NS(x=0.0, y=0.0, z=0.2))))
        state = ros2_base.state_from_odometry(message, 42.0)
        self.assertEqual((state.x, state.y, state.vx, state.vy, state.wz, state.stamp), (1.0, 2.0, 0.1, 0.0, 0.2, 42.0))
        self.assertAlmostEqual(state.yaw, 0.7)
        self.assertEqual(state.blocked, '')

    def test_a_laser_scan_message_becomes_a_base_scan_and_no_return_is_range_max(self):
        message = NS(range_min=0.05, range_max=20.0, angle_min=-math.pi, angle_increment=0.006544985, header=NS(frame_id='base_link'),
                     ranges=[1.0, math.inf, math.nan, 0.01, 25.0, 0.5])
        scan = ros2_base.scan_from_message(message, 7.0)
        self.assertEqual(scan.ranges, (1.0, 20.0, 20.0, 20.0, 20.0, 0.5))  # inf, nan, below range_min, beyond range_max
        self.assertEqual((scan.frame, scan.stamp, scan.angle_increment), ('base_link', 7.0, 0.006544985))
        self.assertEqual([r for _, r in scan.hits()], [1.0, 0.5])


class FakeRclpy:
    """Stand-ins for the modules Ros2Link.open() imports; `published` collects every Twist."""

    def __init__(self):
        self.published, self.subscriptions, self.stop = [], {}, threading.Event()
        outer = self

        class Publisher:
            def publish(self, message):
                outer.published.append((time.monotonic(), (message.linear.x, message.linear.y, message.angular.z)))

        class Node:
            def create_subscription(self, kind, topic, callback, qos):
                outer.subscriptions[topic] = callback

            def create_publisher(self, kind, topic, depth):
                outer.topic = topic
                return Publisher()

            def destroy_node(self):
                pass

        class Executor:
            def add_node(self, node):
                pass

            def spin(self):
                outer.stop.wait(30)

            def shutdown(self):
                outer.stop.set()

        class Client:
            def __init__(self, *args):
                pass

            def server_is_ready(self):
                return True

        def twist():
            return NS(linear=NS(x=0.0, y=0.0, z=0.0), angular=NS(x=0.0, y=0.0, z=0.0))

        def module(name, **members):
            made = types.ModuleType(name)
            made.__dict__.update(members)
            return made

        self.modules = {
            'rclpy': module('rclpy', ok=lambda: True, init=lambda: None, shutdown=lambda: None, create_node=lambda name: Node()),
            'rclpy.action': module('rclpy.action', ActionClient=Client),
            'rclpy.executors': module('rclpy.executors', MultiThreadedExecutor=Executor),
            'rclpy.qos': module('rclpy.qos', qos_profile_sensor_data=object()),
            'control_msgs': module('control_msgs'),
            'control_msgs.action': module('control_msgs.action', FollowJointTrajectory=object),
            'geometry_msgs': module('geometry_msgs'),
            'geometry_msgs.msg': module('geometry_msgs.msg', Twist=twist),
            'nav_msgs': module('nav_msgs'),
            'nav_msgs.msg': module('nav_msgs.msg', Odometry=object),
            'sensor_msgs': module('sensor_msgs'),
            'sensor_msgs.msg': module('sensor_msgs.msg', JointState=object, LaserScan=object),
        }


class LinkWithStandInRos(unittest.TestCase):
    def setUp(self):
        self.ros = FakeRclpy()
        saved = {name: sys.modules.get(name) for name in self.ros.modules}
        sys.modules.update(self.ros.modules)
        self.addCleanup(lambda: [sys.modules.pop(n, None) if old is None else sys.modules.__setitem__(n, old)
                                 for n, old in saved.items()])
        self.link = Ros2Link({'arm_l_controller': ['arm_l_joint1']})
        self.link.open()
        self.addCleanup(self.link.close)

    def twists(self):
        return [values for _, values in self.ros.published]

    def test_it_is_a_base_link_with_a_base(self):
        self.assertIsInstance(self.link, BaseLink)
        self.assertTrue(self.link.has_base())

    def test_a_command_is_sent_at_once_repeated_while_it_lasts_and_ends_with_a_zero(self):
        self.link.send_base_velocity(0.1, 0.0, 0.0, 0.3)
        time.sleep(0.6)
        sent = self.twists()
        self.assertEqual(self.ros.topic, '/cmd_vel')
        self.assertGreaterEqual(sent.count((0.1, 0.0, 0.0)), 4)  # immediately, then every 50 ms for 0.3 s
        self.assertEqual(sent[-1], (0.0, 0.0, 0.0))  # the end of the duration is a zero, not silence
        self.assertEqual(sent.count((0.0, 0.0, 0.0)), 1)
        quiet_at = len(sent)
        time.sleep(0.2)
        self.assertEqual(len(self.twists()), quiet_at)  # and then nothing more

    def test_stop_base_publishes_a_zero_and_the_repeating_ends(self):
        self.link.send_base_velocity(0.0, 0.1, 0.2, 5.0)
        time.sleep(0.12)
        self.link.stop_base()
        time.sleep(0.2)
        sent = self.twists()
        self.assertEqual(sent[-1], (0.0, 0.0, 0.0))
        self.assertEqual(sent.count((0.0, 0.0, 0.0)), 1)

    def test_stop_base_when_nothing_was_sent_still_publishes_one_zero_a_halt_is_never_silent(self):
        self.link.stop_base()  # RV1: a halt always puts a zero on the wire (the old gate on `was driving` lost it in a race)
        time.sleep(0.15)
        self.assertEqual(self.twists(), [(0.0, 0.0, 0.0)])

    def test_close_publishes_a_zero_when_a_command_was_running(self):
        self.link.send_base_velocity(0.1, 0.0, 0.0, 5.0)
        self.link.close()
        self.assertEqual(self.twists()[-1], (0.0, 0.0, 0.0))

    def test_a_bad_command_is_refused(self):
        for bad in ((math.nan, 0.0, 0.0, 1.0), (0.0, 0.0, 0.0, 0.0)):
            with self.assertRaises(LinkError):
                self.link.send_base_velocity(*bad)
        self.assertEqual(self.twists(), [])

    def test_odometry_and_scan_messages_reach_base_pose_and_scan(self):
        self.assertIsNone(self.link.base_pose())
        self.assertIsNone(self.link.scan())
        odometry = NS(pose=NS(pose=NS(position=NS(x=0.5, y=0.0, z=0.0), orientation=quaternion(0.0))),
                      twist=NS(twist=NS(linear=NS(x=0.0, y=0.0, z=0.0), angular=NS(x=0.0, y=0.0, z=0.0))))
        self.ros.subscriptions['/odom'](odometry)
        self.ros.subscriptions['/scan'](NS(range_min=0.05, range_max=20.0, angle_min=-math.pi, angle_increment=0.01,
                                           header=NS(frame_id='base_link'), ranges=[0.3]))
        self.assertEqual(self.link.base_pose().x, 0.5)
        self.assertEqual(self.link.scan().ranges, (0.3,))
        self.assertLess(self.link.now() - self.link.scan().stamp, 1.0)  # stamped when it arrived

    def test_a_link_that_was_never_opened_refuses(self):
        link = Ros2Link({})
        with self.assertRaises(LinkError):
            link.send_base_velocity(0.1, 0.0, 0.0, 1.0)


if __name__ == '__main__':
    unittest.main()
