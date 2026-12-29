"""Job AB: starting the BG2 sim's ROS side (aiworker_robot/sim_ros.py, called by sim/scripts/scene_server.py).

Owner decisions (2026-12-08): the BG2 sim publishes ROS by default (ROS=0 turns it off); without rclpy it serves HTTP only and says
`ROS: off (rclpy missing)`; the process is isolated from the real robot (domain 40 + slot, loopback, no Zenoh) BEFORE rclpy starts and
`assert_isolated` refuses domain 30 or any Zenoh setting. Here rclpy is a fake node (no ROS in the test pythons); the container run is
checked by hand (docs/real_robot.md, "The BG2 sim publishes ROS"). The scene server shares ONE RobotAPI with the bridge.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import contextlib
import importlib.util
import io
import os
import signal
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'sim' / 'scripts'
sys.path.insert(0, str(ROOT))

try:
    from robot_body.simros import NotIsolated, assert_isolated
    from robot_body.unified.api import RobotAPI
    from robot_body.unified.declaration import load_declaration
    from robot_body.unified.fake import FakeDriver
    HAVE_SIMROS = True
except ImportError:  # a robot_body without the simros package
    HAVE_SIMROS = False

from aiworker_robot import sim_ros  # noqa: E402  (imports without ROS or robot_body.simros: it says ROS: off then)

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


def make_api():
    declaration = load_declaration(ROOT / 'robot.yaml', 'ffw_bg2', 'mujoco')
    return RobotAPI(declaration, FakeDriver(declaration))


def start(api, env=None, **kwargs):
    """start_scene_ros on a fake rclpy node; the process environment is the one of the test."""
    node = FakeNode()
    status, bridge = sim_ros.start_scene_ros(api, env=env, node_factory=lambda: node, hooks=HOOKS, log=lambda text: None, **kwargs)
    return status, bridge, node


class WithAnApi(unittest.TestCase):
    def setUp(self):
        self.api = make_api()
        self.addCleanup(self.api.close)


@unittest.skipUnless(HAVE_SIMROS, 'needs a robot_body with the simros adapters (branch ros-all) and aiworker_robot.sim_ros')
class RosOnByDefault(WithAnApi):
    def test_it_is_on_in_the_sims_own_domain_with_the_profiles_topics_and_the_four_controllers(self):
        with mock.patch.dict(os.environ):
            os.environ.pop('ROS', None)
            status, bridge, node = start(self.api)
        self.assertEqual(status.line(), 'ROS: on domain 41')  # 40 + the profile's slot 1
        self.assertIsNotNone(bridge)
        topics = {topic for _, topic in node.publishers}
        self.assertIn('/joint_states', topics)
        self.assertIn('/estop/state', topics)
        self.assertIn('/zed/zed_node/rgb/image_rect_color/compressed', topics)
        self.assertIn('/sim_overview/color/image_rect_raw/compressed', topics)
        self.assertFalse({topic for topic in topics if 'image_raw' in topic or topic.startswith('/aiworker')}, topics)  # the old topic
        self.assertFalse({'/odom', '/scan', '/tf'} & topics)  # a BG2 has no base
        self.assertEqual(sorted(topic for _, topic in node.subscriptions),
                         ['/arm_l_controller/joint_trajectory', '/arm_r_controller/joint_trajectory',
                          '/head_controller/joint_trajectory', '/lift_controller/joint_trajectory'])

    def test_the_bridge_uses_the_one_api_the_service_serves(self):
        with mock.patch.dict(os.environ):
            os.environ.pop('ROS', None)
            _status, bridge, _node = start(self.api)
        self.assertIs(bridge.backend.view.api, self.api)  # one RobotAPI: one e-stop latch
        self.api.estop()
        self.assertTrue(bridge.backend.estop())

    def test_the_status_line_is_written_for_make_to_read(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'sub' / 'ros_status_22021.txt'
            with mock.patch.dict(os.environ):
                os.environ.pop('ROS', None)
                start(self.api, status_file=target)
            self.assertEqual(target.read_text().strip(), 'ROS: on domain 41')

    def test_stopping_cancels_what_the_ros_side_runs_and_leaves_the_api_open(self):
        with mock.patch.dict(os.environ):
            os.environ.pop('ROS', None)
            _status, bridge, _node = start(self.api)
        stopped = []
        bridge.transport.shutdown = lambda: stopped.append(True)
        sim_ros.stop_scene_ros(bridge)
        self.assertEqual(stopped, [True])
        self.assertTrue(self.api.health()['ok'])  # the API is the service's: the scene server closes it
        sim_ros.stop_scene_ros(None)  # nothing to stop is fine


@unittest.skipUnless(HAVE_SIMROS, 'needs a robot_body with the simros adapters (branch ros-all) and aiworker_robot.sim_ros')
class ProcessIsIsolated(WithAnApi):
    """The process environment is made safe BEFORE the node exists (the factory sees it)."""

    def test_the_node_is_made_in_domain_41_with_no_zenoh_even_from_the_real_robots_shell(self):
        seen = {}

        def factory():
            seen.update(os.environ)  # what rclpy would read at init
            return FakeNode()

        with mock.patch.dict(os.environ, REAL_ENV):
            os.environ.pop('ROS', None)
            status, bridge = sim_ros.start_scene_ros(self.api, node_factory=factory, hooks=HOOKS, log=lambda text: None)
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

    def test_a_start_that_would_reach_the_real_robots_domain_does_not_start(self):
        """A caller-given environment is never trusted: the profile's slot decides the domain, domain 30 can not come out."""
        status, bridge, node = start(self.api, env=dict(REAL_ENV))
        self.assertTrue(status.on)  # isolation_env REPLACED the domain, it did not refuse the shell
        self.assertNotEqual(status.domain, 30)
        self.assertEqual(status.domain, 41)


@unittest.skipUnless(HAVE_SIMROS, 'needs a robot_body with the simros adapters (branch ros-all) and aiworker_robot.sim_ros')
class RosOff(WithAnApi):
    def test_ros_0_in_the_environment_turns_it_off_and_says_why(self):
        with mock.patch.dict(os.environ, {'ROS': '0'}):
            status, bridge, node = start(self.api)
        self.assertEqual(status.line(), 'ROS: off (ROS=0)')
        self.assertIsNone(bridge)
        self.assertEqual(node.publishers, [])  # no node was asked for anything

    def test_ros_off_leaves_the_process_environment_alone(self):
        with mock.patch.dict(os.environ, {'ROS': '0', 'ROS_DOMAIN_ID': '52'}):
            start(self.api)
            self.assertEqual(os.environ['ROS_DOMAIN_ID'], '52')

    def test_a_machine_without_rclpy_says_so_and_does_not_fail(self):
        with mock.patch.dict(os.environ):
            os.environ.pop('ROS', None)
            with mock.patch('robot_body.simros.status.rclpy_available', return_value=False):
                status, bridge = sim_ros.start_scene_ros(self.api, log=lambda text: None)
        self.assertEqual(status.line(), 'ROS: off (rclpy missing)')
        self.assertIsNone(bridge)

    def test_an_unreadable_profile_is_a_reason_not_a_crash(self):
        status, bridge = sim_ros.start_scene_ros(self.api, profile_name='no_such_robot', env={}, log=lambda text: None)
        self.assertFalse(status.on)
        self.assertTrue(status.line().startswith('ROS: off ('), status.line())
        self.assertIsNone(bridge)

    def test_the_isaac_backend_is_off_with_its_reason_and_never_touches_ros(self):
        with mock.patch.dict(os.environ):
            os.environ.pop('ROS', None)
            status, bridge, node = start(self.api, backend='issac')
        self.assertEqual(status.line(), 'ROS: off (Isaac backend: the ROS side is not wired for it)')
        self.assertIsNone(bridge)
        self.assertEqual(node.publishers, [])

    def test_the_off_words_are_written_too(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'ros_status.txt'
            with mock.patch.dict(os.environ, {'ROS': '0'}):
                start(self.api, status_file=target)
            self.assertEqual(target.read_text().strip(), 'ROS: off (ROS=0)')


@unittest.skipUnless(HAVE_SIMROS, 'needs a robot_body with the simros adapters (branch ros-all) and aiworker_robot.sim_ros')
class DomainForTheScripts(unittest.TestCase):
    """run_scene.sh asks `python -m aiworker_robot.real.sim_ros_backend domain ffw_bg2` so that the API meets the sim's topics."""

    def test_the_domain_is_40_plus_the_profiles_slot_and_never_the_real_robots(self):
        from aiworker_robot.real.sim_ros_backend import sim_domain_of
        self.assertEqual(sim_domain_of('ffw_bg2'), 41)
        self.assertNotEqual(sim_domain_of('ffw_bg2'), 30)

    def test_the_module_prints_it_for_the_bg2_profile(self):
        from aiworker_robot.real.sim_ros_backend import main
        with mock.patch('builtins.print') as shown:
            self.assertEqual(main(['domain', 'ffw_bg2']), 0)
            shown.assert_called_with(41)


def import_server():
    """sim/scripts/scene_server.py as a fresh module."""
    spec = importlib.util.spec_from_file_location('scene_server_ros_test', SCRIPTS / 'scene_server.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Door:
    """Stands in for the built service: a real API over robot_body's fake driver, no scene and no port."""

    def __init__(self):
        self.api, self.world, self.port = make_api(), mock.Mock(), 0

    def close(self):
        pass


@unittest.skipUnless(HAVE_SIMROS, 'needs a robot_body with the simros adapters (branch ros-all) and aiworker_robot.sim_ros')
class SceneServerStartsAndStopsTheBridge(unittest.TestCase):
    """main() of the scene server: the ROS side starts on the door's API after the latch, stops before the door closes."""

    def run_main(self, env):
        server, calls, door = import_server(), [], Door()
        self.addCleanup(door.api.close)

        def start_ros(api, **kwargs):
            calls.append(('start', api is door.api, kwargs))
            return SimpleNamespace(on=True, domain=41, line=lambda: 'ROS: on domain 41'), 'bridge'

        with tempfile.TemporaryDirectory() as latch, mock.patch.dict(os.environ, dict(env, ROBOT_LATCH_DIR=latch)), \
                mock.patch.object(server, 'build_door', lambda: door), \
                mock.patch.object(server, 'serve', lambda door, stop: calls.append(('serve',))), \
                mock.patch.object(sim_ros, 'start_scene_ros', start_ros), \
                mock.patch.object(sim_ros, 'stop_scene_ros', lambda bridge: calls.append(('stop', bridge))), \
                mock.patch.object(signal, 'signal'), contextlib.redirect_stdout(io.StringIO()):
            server.main()
        return calls

    def test_the_bridge_gets_the_servers_own_api_and_stops_after_serving(self):
        calls = self.run_main({})
        self.assertEqual([call[0] for call in calls], ['start', 'serve', 'stop'])
        self.assertTrue(calls[0][1], 'the bridge must be made on door.api, not on an API of its own')
        self.assertEqual(calls[2], ('stop', 'bridge'))

    def test_the_status_file_and_the_backend_come_from_the_environment(self):
        calls = self.run_main({'ROS_STATUS_FILE': '/x/ros_status_22021.txt', 'BACKEND': 'mujoco'})
        self.assertEqual(calls[0][2]['status_file'], '/x/ros_status_22021.txt')
        self.assertEqual(calls[0][2]['backend'], 'mujoco')

    def test_the_scene_route_tells_whether_the_ros_bridge_is_there(self):
        from aiworker_robot.service import SceneWorld
        world = SceneWorld(SimpleNamespace(items=lambda: {}, camera_names=lambda: ['head_cam']), 'x', 'ffw_bg2')
        self.assertFalse(world.info()['ros_bridge'])  # before the start, and for a service without the bridge: as always
        world.ros_bridge = True
        self.assertTrue(world.info()['ros_bridge'])
        door = Door()
        door.world = SceneWorld(SimpleNamespace(items=lambda: {}, camera_names=lambda: []), 'x', 'ffw_bg2')
        server = import_server()
        with tempfile.TemporaryDirectory() as latch, mock.patch.dict(os.environ, ROBOT_LATCH_DIR=latch), \
                mock.patch.object(server, 'build_door', lambda: door), mock.patch.object(server, 'serve', lambda door, stop: None), \
                mock.patch.object(sim_ros, 'start_scene_ros', lambda api, **kwargs: (SimpleNamespace(on=True), None)), \
                mock.patch.object(signal, 'signal'), contextlib.redirect_stdout(io.StringIO()):
            server.main()
        self.assertTrue(door.world.info()['ros_bridge'])

    def test_the_old_image_publisher_is_not_started_any_more(self):
        self.assertNotIn('camera_publisher', (SCRIPTS / 'scene_server.py').read_text())


if __name__ == '__main__':
    unittest.main()
