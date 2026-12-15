"""The launcher: python -m aiworker_robot.serve starts robot_agent's API with the two skills and four cameras."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import contextlib
import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import types
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

from body_needed import needs_body  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
try:
    import fastapi  # noqa: F401
    import robot_agent  # noqa: F401
    import uvicorn  # noqa: F401
    READY = True
except ImportError:  # system python lacks them: the test skips
    READY = False


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def get(url):
    with urllib.request.urlopen(url, timeout=10) as response:
        return json.loads(response.read())


class CameraKindTest(unittest.TestCase):
    """Live ROS topics need rclpy in the API process; without it the cameras fall back to http, said in one log line."""

    def setUp(self):
        sys.path.insert(0, str(ROOT))
        from aiworker_robot import serve
        self.serve = serve

    def test_auto_is_ros_topic_when_rclpy_imports_else_http(self):
        self.assertEqual(self.serve.choose_camera_kind('auto', True), 'ros_topic')
        self.assertEqual(self.serve.choose_camera_kind('auto', False), 'http')

    def test_http_is_always_http(self):
        self.assertEqual(self.serve.choose_camera_kind('http', True), 'http')

    def test_ros_topic_without_rclpy_is_an_error_not_a_silent_fallback(self):
        with self.assertRaises(SystemExit):
            self.serve.choose_camera_kind('ros_topic', False)

    def test_ros_topic_turns_the_agent_ros_on_and_http_leaves_it_off(self):
        env = {}
        self.serve.set_agent_ros('ros_topic', env)
        self.assertEqual(env['ROBOT_AGENT_ROS'], 'on')
        env = {}
        self.serve.set_agent_ros('http', env)
        self.assertEqual(env['ROBOT_AGENT_ROS'], 'off')

    def test_the_default_option_is_auto(self):
        self.assertEqual(self.serve.parse_args([]).camera_kind, 'auto')


@needs_body
class LatchedStart(unittest.TestCase):
    """The scene server keeps its e-stop latch over a restart: the API started over it must say so too."""

    def test_an_api_started_over_a_latched_scene_server_starts_latched(self):
        sys.path.insert(0, str(ROOT))
        from aiworker_robot import serve
        from aiworker_robot.skills._motion_client import MotionClient
        pressed, at_serving = [], []
        package, core = types.ModuleType('robot_agent'), types.ModuleType('robot_agent.core')
        factory = types.ModuleType('robot_agent.app_factory')
        factory.create_app = lambda *args, **kwargs: 'app'
        estop = types.SimpleNamespace(latched=lambda: bool(pressed), press=pressed.append)
        package.core, package.app_factory, core.estop = core, factory, estop
        fakes = {'robot_agent': package, 'robot_agent.core': core, 'robot_agent.core.estop': estop,
                 'robot_agent.app_factory': factory}
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(sys.modules, fakes), \
                mock.patch.dict(os.environ), mock.patch.object(MotionClient, 'health', lambda self: {'estopped': True}), \
                mock.patch.object(serve.shared, 'run_app', lambda *args: at_serving.append(list(pressed))), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(serve.main(['--config-dir', folder, '--camera-kind', 'http']), 0)
        self.assertEqual(at_serving, [[None]])  # pressed before the first request is served


@unittest.skipUnless(READY, 'needs robot_agent, fastapi and uvicorn (python of env sym)')
class ServeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        port = free_port()
        env = {k: v for k, v in os.environ.items() if k != 'ROBOT_AGENT_ROS'}  # the launcher must set it itself
        cls.proc = subprocess.Popen(
            [sys.executable, '-B', '-m', 'aiworker_robot.serve', '--port', str(port), '--run-dir', cls.tmp.name,
             '--scene-port', '9999'], cwd=str(ROOT), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        cls.base = 'http://127.0.0.1:%d' % port
        for _ in range(60):  # wait up to 60 s for the API
            try:
                get(cls.base + '/skills')
                return
            except OSError:
                time.sleep(1)
        cls.proc.kill()
        raise RuntimeError('API did not start')

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        cls.proc.wait(timeout=10)
        cls.tmp.cleanup()

    def test_skills_lists_the_two_skills(self):
        listed = {s['name'] for s in get(self.base + '/skills')}
        # warmup_servers is the core's own skill: robot_agent lists it for every robot
        self.assertEqual(listed, {'warmup_servers', 'scene_info', 'look', 'arm_joints', 'arm_pose', 'movej', 'movel', 'movet', 'grip', 'lift', 'dlift', 'moveh', 'init_arm', 'move_to', 'find', 'pick', 'place', 'grasp_succeed'})

    def test_connects_lists_the_four_cameras(self):
        names = {c['name'] for c in get(self.base + '/connects')}
        cards = {'vlm', 'stt', 'detector', 'vla_bin'}  # the declared AI cards are connections of the location too
        self.assertEqual(names, {'overview', 'head_cam', 'wrist_l_cam', 'wrist_r_cam'} | cards)


if __name__ == '__main__':
    unittest.main()
