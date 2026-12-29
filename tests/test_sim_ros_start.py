"""Job C2: starting the SG2 sim's ROS side (`python -m aiworker_robot.real --link mujoco`, aiworker_robot/real/sim_ros_backend.py).

Owner decisions (2026-12-08): the SG2 sim publishes ROS by default (`--ros 0` or ROS=0 turns it off); without rclpy it runs HTTP
only and says `ROS: off (rclpy missing)`; the process is isolated from the real robot (domain 40 + slot, loopback, no Zenoh) BEFORE
rclpy starts, and `assert_isolated` refuses domain 30 or any Zenoh setting. Here rclpy is a fake node: no ROS is installed in the
test pythons. The container run is checked by hand (docs/real_robot.md, "The SG2 sim publishes ROS"). Needs robot_body with `simros`.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import sys
import tempfile
import unittest
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault('MUJOCO_GL', 'egl')  # headless rendering; set before mujoco is imported
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'sim' / 'scripts'))  # scene_loader

from aiworker_robot.real import __main__ as service_main
from aiworker_robot.real.link import FakeLink

try:
    from robot_body.simros import NotIsolated, assert_isolated
    from aiworker_robot.real.sim_ros_backend import start_sim_ros
    HAVE_SIMROS = True
except ImportError:  # a robot_body without the simros package, or the module is not written yet
    HAVE_SIMROS = False

try:
    import mujoco  # noqa: F401
    import scene_loader
    HAVE_SIM = scene_loader.models_available()
except ImportError:  # the system python has no mujoco
    HAVE_SIM = False

REAL_ENV = {  # what a shell of the real robot's container has: its domain and its Zenoh router
    'ROS_DOMAIN_ID': '30', 'RMW_IMPLEMENTATION': 'rmw_zenoh_cpp', 'ZENOH_CONFIG_OVERRIDE': 'connect/endpoints=["tcp/192.168.6.2:7447"]',
    'ZENOH_SESSION_CONFIG_URI': '/x.json5', 'RMW_ZENOH_FOO': '1',
}


class FakeNode:
    """What the bridge asks of an rclpy node."""

    def __init__(self):
        self.publishers, self.subscriptions, self.timers = [], [], []

    def create_publisher(self, cls, topic, qos):
        self.publishers.append((cls.__name__, topic))
        return SimpleNamespace(publish=lambda msg: None)

    def create_subscription(self, cls, topic, callback, depth):
        self.subscriptions.append((cls.__name__, topic))

    def create_timer(self, period, callback):
        self.timers.append(period)

    def count_subscribers(self, topic):
        return 0

    def get_clock(self):
        return SimpleNamespace(now=lambda: SimpleNamespace(to_msg=lambda: SimpleNamespace(sec=1, nanosec=0)))


def fake_message_class(msg_type):
    return type(msg_type.rpartition('/')[2], (SimpleNamespace,), {})


HOOKS = {'loader': fake_message_class, 'qos': lambda name: name, 'spinner': lambda node: None}


def start(env=None, **kwargs):
    """start_sim_ros on a fake link and a fake rclpy node; the process environment is the one of the test."""
    node = FakeNode()
    status, bridge = start_sim_ros(FakeLink(['a']), lambda: False, 'ffw_sg2', env=env, node_factory=lambda: node,
                                   hooks=HOOKS, log=lambda text: None, **kwargs)
    return status, bridge, node


@unittest.skipUnless(HAVE_SIMROS, 'needs a robot_body with robot_body.simros (branch ros-sim) and sim_ros_backend.py')
class RosOnByDefault(unittest.TestCase):
    def test_it_is_on_in_the_sims_own_domain_with_the_profiles_topics_and_the_four_controllers(self):
        with mock.patch.dict(os.environ, {'ROS': ''}):
            os.environ.pop('ROS')
            status, bridge, node = start()
        self.assertEqual(status.line(), 'ROS: on domain 41')  # 40 + the profile's slot 1
        self.assertIsNotNone(bridge)
        topics = {topic for _, topic in node.publishers}
        self.assertTrue({'/joint_states', '/odom', '/scan', '/estop/state', '/tf'} <= topics, topics)
        self.assertEqual(sorted(topic for _, topic in node.subscriptions),
                         ['/arm_l_controller/joint_trajectory', '/arm_r_controller/joint_trajectory',
                          '/head_controller/joint_trajectory', '/lift_controller/joint_trajectory'])

    def test_the_status_line_is_written_for_make_to_read(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'sub' / 'ros_status_22021.txt'
            with mock.patch.dict(os.environ):
                os.environ.pop('ROS', None)
                start(status_file=target)
            self.assertEqual(target.read_text().strip(), 'ROS: on domain 41')


@unittest.skipUnless(HAVE_SIMROS, 'needs a robot_body with robot_body.simros (branch ros-sim) and sim_ros_backend.py')
class ProcessIsIsolated(unittest.TestCase):
    """The process environment is made safe BEFORE the node exists (the factory sees it)."""

    def test_the_node_is_made_in_domain_41_with_no_zenoh_even_from_the_real_robots_shell(self):
        seen = {}

        def factory():
            seen.update(os.environ)  # what rclpy would read at init
            return FakeNode()

        with mock.patch.dict(os.environ, REAL_ENV):
            os.environ.pop('ROS', None)
            status, bridge = start_sim_ros(FakeLink(['a']), lambda: False, 'ffw_sg2', node_factory=factory, hooks=HOOKS,
                                           log=lambda text: None)
            self.assertTrue(status.on, status.line())
            for source in (seen, os.environ):
                self.assertEqual(source['ROS_DOMAIN_ID'], '41')
                self.assertEqual(source['ROS_LOCALHOST_ONLY'], '1')
                self.assertEqual(source['ROS_AUTOMATIC_DISCOVERY_RANGE'], 'LOCALHOST')
                self.assertEqual([key for key in source if key.startswith(('ZENOH_', 'RMW_ZENOH'))], [])
                self.assertNotIn('zenoh', source.get('RMW_IMPLEMENTATION', '').lower())
            assert_isolated(os.environ)  # the guard agrees with the process it guards

    def test_the_guard_refuses_the_real_robots_domain_and_any_zenoh_setting(self):
        with self.assertRaises(NotIsolated):
            assert_isolated({'ROS_DOMAIN_ID': '30', 'ROS_LOCALHOST_ONLY': '1'})
        with self.assertRaises(NotIsolated):
            assert_isolated({'ROS_DOMAIN_ID': '41', 'ROS_LOCALHOST_ONLY': '1', 'ZENOH_CONFIG_OVERRIDE': 'x'})


@unittest.skipUnless(HAVE_SIMROS, 'needs a robot_body with robot_body.simros (branch ros-sim) and sim_ros_backend.py')
class RosOff(unittest.TestCase):
    def test_ros_0_in_the_environment_turns_it_off_and_says_why(self):
        with mock.patch.dict(os.environ, {'ROS': '0'}):
            status, bridge, node = start()
        self.assertEqual(status.line(), 'ROS: off (ROS=0)')
        self.assertIsNone(bridge)
        self.assertEqual(node.publishers, [])  # no node was asked for anything

    def test_ros_off_leaves_the_process_environment_alone(self):
        with mock.patch.dict(os.environ, {'ROS': '0', 'ROS_DOMAIN_ID': '52'}):
            start()
            self.assertEqual(os.environ['ROS_DOMAIN_ID'], '52')

    def test_a_machine_without_rclpy_says_so_and_does_not_fail(self):
        with mock.patch.dict(os.environ):
            os.environ.pop('ROS', None)
            with mock.patch('robot_body.simros.status.rclpy_available', return_value=False):
                status, bridge = start_sim_ros(FakeLink(['a']), lambda: False, 'ffw_sg2', log=lambda text: None)
        self.assertEqual(status.line(), 'ROS: off (rclpy missing)')
        self.assertIsNone(bridge)

    def test_an_unreadable_profile_is_a_reason_not_a_crash(self):
        status, bridge = start_sim_ros(FakeLink(['a']), lambda: False, 'no_such_robot', env={}, log=lambda text: None)
        self.assertFalse(status.on)
        self.assertTrue(status.line().startswith('ROS: off ('), status.line())
        self.assertIsNone(bridge)

    def test_the_off_words_are_written_too(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'ros_status.txt'
            with mock.patch.dict(os.environ, {'ROS': '0'}):
                start(status_file=target)
            self.assertEqual(target.read_text().strip(), 'ROS: off (ROS=0)')


@unittest.skipUnless(HAVE_SIMROS, 'needs a robot_body with robot_body.simros (branch ros-sim) and sim_ros_backend.py')
class DomainForTheScripts(unittest.TestCase):
    """run_scene.sh asks `python -m aiworker_robot.real.sim_ros_backend domain` so that the API meets the sim's topics."""

    def test_the_domain_is_40_plus_the_profiles_slot_and_never_the_real_robots(self):
        from aiworker_robot.real.sim_ros_backend import sim_domain_of
        self.assertEqual(sim_domain_of('ffw_sg2'), 41)
        self.assertNotEqual(sim_domain_of('ffw_sg2'), 30)

    def test_the_module_prints_it_and_says_no_for_a_bad_profile(self):
        from aiworker_robot.real.sim_ros_backend import main
        with mock.patch('builtins.print') as shown:
            self.assertEqual(main(['domain']), 0)
            shown.assert_called_with(41)
        with mock.patch('builtins.print'):
            self.assertEqual(main(['domain', 'no_such_robot']), 1)
            self.assertEqual(main([]), 2)


class CommandLine(unittest.TestCase):
    def test_ros_is_a_flag_with_the_status_file_and_defaults_to_the_environment(self):
        args = service_main.parse_args(['--port', '1'])
        self.assertIsNone(args.ros)  # not given: the ROS variable decides, on by default
        self.assertIsNone(args.ros_status_file)
        args = service_main.parse_args(['--port', '1', '--ros', '0', '--ros-status-file', '/x/y.txt'])
        self.assertEqual((args.ros, args.ros_status_file), ('0', '/x/y.txt'))
        self.assertEqual(service_main.parse_args(['--port', '1', '--ros', '1']).ros, '1')

    def test_a_wrong_ros_value_is_refused(self):
        with self.assertRaises(SystemExit), mock.patch('sys.stderr'):
            service_main.parse_args(['--port', '1', '--ros', 'maybe'])


@unittest.skipUnless(HAVE_SIMROS and HAVE_SIM, 'needs the sim python (mujoco), the robot model and robot_body.simros')
class HttpStillWorksWithRosOff(unittest.TestCase):
    def check(self, env, expected):
        with tempfile.TemporaryDirectory() as latch, mock.patch.dict(os.environ, env):
            if 'ROS' not in env:
                os.environ.pop('ROS', None)
            # D1: the profile is named: the suite's AIWORKER_PROFILE is the BG2's (tests/offline_guard.py), the service is the SG2's
            args = service_main.parse_args(['--port', '0', '--link', 'mujoco', '--profile', 'ffw_sg2', '--latch-dir', latch])
            api, service = service_main.build(args)
            try:
                service.start()
                with mock.patch('robot_body.simros.status.rclpy_available', return_value=False):
                    status, bridge = service_main.start_ros(args, api)  # the wiring main() does after build()
                self.assertEqual(status.line(), expected)
                with urllib.request.urlopen('http://127.0.0.1:%d/health' % service.port, timeout=30) as reply:
                    self.assertEqual(reply.status, 200)
            finally:
                service.close()
                api.close()

    def test_ros_0_and_the_service_answers(self):
        self.check({'ROS': '0'}, 'ROS: off (ROS=0)')

    def test_no_rclpy_and_the_service_answers(self):
        self.check({}, 'ROS: off (rclpy missing)')


if __name__ == '__main__':
    unittest.main()
