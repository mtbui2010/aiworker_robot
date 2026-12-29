"""The robot package for robot_agent: skill table, manifest (matches the profile), adapter, and the two real skills."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from aiworker_robot import profile

PKG_DIR = Path(__file__).resolve().parents[1] / 'aiworker_robot'
try:
    import robot_agent  # noqa: F401
    HAVE_ROBOT_AGENT = True
except ImportError:  # system python has no robot_agent: those tests skip
    HAVE_ROBOT_AGENT = False


class FakeScene(BaseHTTPRequestHandler):
    """Stands in for sim/scripts/scene_server.py: /scene and POST /camera/<name>."""
    seen = []  # (method, path) of every request, for the tests

    def _json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        FakeScene.seen.append(('GET', self.path))
        self._json({'scene': 'fake', 'cameras': ['head_cam']} if self.path == '/scene' else {'error': 'nf'},
                   200 if self.path == '/scene' else 404)

    def do_POST(self):
        FakeScene.seen.append(('POST', self.path))
        if self.path == '/camera/head_cam':
            self._json({'rgb': 'AAAA', 'width': 640, 'height': 480})
        else:
            self._json({'error': 'unknown camera'}, 404)

    def log_message(self, *args):  # keep the test output quiet
        pass


class SkillsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), FakeScene)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = 'http://127.0.0.1:%d' % cls.server.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def setUp(self):
        import os
        self._old = os.environ.get('AIWORKER_SCENE_URL')
        os.environ['AIWORKER_SCENE_URL'] = self.url  # the skills read the scene server address from here
        FakeScene.seen.clear()

    def tearDown(self):
        import os
        if self._old is None:
            os.environ.pop('AIWORKER_SCENE_URL', None)
        else:
            os.environ['AIWORKER_SCENE_URL'] = self._old

    def test_scene_info_returns_the_scene_dict(self):
        from aiworker_robot.skills.scene import scene_info
        out = scene_info(None)
        self.assertTrue(out['isdone'])
        self.assertEqual(out['scene'], 'fake')
        self.assertIn(('GET', '/scene'), FakeScene.seen)

    def test_look_posts_to_the_camera_and_reports_the_size(self):
        from aiworker_robot.skills.scene import look
        out = look(None)  # default camera is head_cam
        self.assertTrue(out['isdone'])
        self.assertEqual((out['width'], out['height']), (640, 480))
        self.assertIn(('POST', '/camera/head_cam'), FakeScene.seen)

    def test_look_unknown_camera_is_a_failure_not_a_crash(self):
        from aiworker_robot.skills.scene import look
        out = look(None, camera='nope')
        self.assertFalse(out['isdone'])
        self.assertIn('nope', out['msg'])

    def test_scene_server_down_is_a_failure_not_a_crash(self):
        import os
        from aiworker_robot.skills.scene import scene_info
        os.environ['AIWORKER_SCENE_URL'] = 'http://127.0.0.1:1'  # nothing listens here
        out = scene_info(None)
        self.assertFalse(out['isdone'])
        self.assertTrue(out['msg'])

    def test_default_scene_url_is_the_scene_port(self):
        import os
        from aiworker_robot.skills.scene import scene_url
        os.environ.pop('AIWORKER_SCENE_URL', None)
        self.assertEqual(scene_url(), 'http://127.0.0.1:22021')


class SkillTableTest(unittest.TestCase):
    def test_skill_configs_name_two_real_functions(self):
        import importlib
        from aiworker_robot.configs.skills_config import SKILL_CONFIGS
        self.assertEqual(set(SKILL_CONFIGS), {'scene_info', 'look', 'arm_joints', 'arm_pose', 'movej', 'movel', 'movet', 'grip', 'lift', 'dlift', 'moveh', 'init_arm', 'move_to', 'find', 'pick', 'place', 'grasp_succeed'})
        for name, (module, func) in SKILL_CONFIGS.items():
            self.assertTrue(callable(getattr(importlib.import_module(module), func)), name)


@unittest.skipUnless(HAVE_ROBOT_AGENT, 'needs robot_agent (python of env sym)')
class ManifestTest(unittest.TestCase):
    def load(self):
        from robot_agent.contract import Manifest
        return Manifest.from_yaml(PKG_DIR / 'configs' / 'manifest.yaml')

    def test_check_manifest_passes(self):
        from robot_agent.contract.check_manifest import check
        report = check(PKG_DIR)
        self.assertTrue(report.ok, report.format())

    def test_manifest_matches_profile(self):
        p = profile.load('ffw_bg2')
        m = self.load()
        self.assertEqual(m.arms, profile.value(p, 'arms.count'))  # two arms
        self.assertEqual(m.has('lift'), profile.has(p, 'lift'))
        self.assertEqual(m.has('base'), profile.has(p, 'base_motion'))  # no mobile base
        self.assertEqual(m.has('head'), profile.has(p, 'head_camera'))
        self.assertEqual(len(m.hands), profile.value(p, 'grippers.count'))

    def test_manifest_declares_the_two_skills(self):
        self.assertEqual({s.name for s in self.load().skills}, {'scene_info', 'look', 'arm_joints', 'arm_pose', 'movej', 'movel', 'movet', 'grip', 'lift', 'dlift', 'moveh', 'init_arm', 'move_to', 'find', 'pick', 'place', 'grasp_succeed'})

    def test_adapter_loads_and_binds(self):
        from robot_agent.contract.legacy_adapter import load_adapter
        adapter = load_adapter('aiworker_robot')
        self.assertEqual(adapter.manifest.robot, 'aiworker_robot')


if __name__ == '__main__':
    unittest.main()
