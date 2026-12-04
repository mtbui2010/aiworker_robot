"""The test suite cannot reach a running sim or service (tests/offline_guard.py), however it is started.

Nothing here talks to a real port: the real connect calls are replaced by a recorder before any attempt.
"""
import offline_guard  # noqa: F401  (first: the suite must not reach a running sim)

import ast
import os
import socket
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent
sys.path.insert(0, str(ROOT))  # the package, also when started from tests/ or as a script

from aiworker_robot.skills._motion_client import MotionClient, MotionError  # noqa: E402
from aiworker_robot.skills.head import moveh  # noqa: E402
from aiworker_robot.skills._motion_client import DEFAULT_SCENE_URL  # noqa: E402
from aiworker_robot.skills.scene import rgbd_shot, scene_info, scene_url  # noqa: E402
# API ports (real, mujoco, isaac), scene ports of both releases, a second slot's pair, ollama
SERVICE_PORTS = (8210, 8211, 8212, 8221, 9011, 9012, 9021, 11434)
ALLOWED_BEFORE_GUARD = {'__future__', 'sys', 'pathlib'}  # enough to put tests/ on sys.path


class Installed(unittest.TestCase):
    """Also run in child processes, one per way of starting the tests."""

    def test_the_guard_is_in_place(self):
        self.assertIs(socket.socket.connect, offline_guard.guarded_connect)
        self.assertIs(socket.socket.connect_ex, offline_guard.guarded_connect_ex)
        for name, url in offline_guard.SERVICE_ENV.items():
            self.assertEqual(os.environ.get(name), url, name)


class NoLiveServiceTest(unittest.TestCase):
    def setUp(self):
        # checked first: without the guard nothing below may run, it would reach a real port
        self.assertIs(socket.socket.connect, offline_guard.guarded_connect)
        self.reached = []  # addresses that got past the guard

        def record(sock, address):
            self.reached.append(address)
            raise ConnectionRefusedError('recorded, not sent')

        for name in ('_real_connect', '_real_connect_ex'):
            patch = mock.patch.object(offline_guard, name, record)
            patch.start()
            self.addCleanup(patch.stop)

    def test_skills_use_a_dead_address_by_default(self):
        self.assertEqual(scene_url(), 'http://127.0.0.1:1')

    def test_a_skill_call_cannot_connect_to_the_default_address(self):
        with mock.patch.dict(os.environ):
            os.environ.pop('AIWORKER_SCENE_URL')  # as if a test had removed the redirect
            self.assertEqual(scene_url(), DEFAULT_SCENE_URL)
            for result in (scene_info(), rgbd_shot(), moveh(inputs='down')):
                self.assertFalse(result['isdone'])
                self.assertIn('blocked by the test guard', result['msg'])
            with self.assertRaisesRegex(MotionError, 'blocked by the test guard'):
                MotionClient().move_joints({'lift_joint': 0.0})
        self.assertEqual(self.reached, [])

    def test_service_ports_and_other_hosts_are_refused(self):
        addresses = [('127.0.0.1', port) for port in SERVICE_PORTS] + [('192.0.2.1', 80)]
        for address in addresses:
            with self.subTest(address=address):
                with self.assertRaises(ConnectionRefusedError):
                    socket.create_connection(address, timeout=1)
                with socket.socket() as probe:
                    self.assertNotEqual(probe.connect_ex(address), 0)
        self.assertEqual(self.reached, [])

    def test_a_server_of_this_process_is_reachable(self):
        with socket.socket() as server:
            server.bind(('127.0.0.1', 0))
            port = server.getsockname()[1]
            self.assertTrue(offline_guard.is_allowed(('127.0.0.1', port)))
            self.assertFalse(offline_guard.is_allowed(('192.0.2.1', port)))  # same port, other host


def imports_before_guard(source):
    """The modules a test file imports before `import offline_guard`, or None when it never imports it."""
    earlier = []
    for node in ast.parse(source).body:
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module]
        else:
            continue
        if 'offline_guard' in names:
            return earlier
        earlier += names
    return None


def bypasses_guard(source):
    earlier = imports_before_guard(source)
    return earlier is None or not set(earlier) <= ALLOWED_BEFORE_GUARD


class EveryTestModuleTest(unittest.TestCase):
    def test_every_test_module_imports_the_guard_first(self):
        modules = sorted(TESTS.rglob('test*.py'))
        self.assertGreater(len(modules), 70)  # the scan really sees the suite
        bad = [str(p.relative_to(ROOT)) for p in modules if bypasses_guard(p.read_text(encoding='utf-8'))]
        self.assertEqual(bad, [], 'add `import offline_guard` before the other imports')

    def test_the_check_catches_a_bypass(self):
        self.assertTrue(bypasses_guard('import unittest\n'))
        self.assertTrue(bypasses_guard('import urllib.request\nimport offline_guard\n'))
        self.assertFalse(bypasses_guard('"""d"""\nimport sys\nimport offline_guard\nimport os\n'))


class EveryWayOfStartingTest(unittest.TestCase):
    def test_the_guard_is_in_place_however_the_tests_start(self):
        env = {k: v for k, v in os.environ.items() if k not in offline_guard.SERVICE_ENV}
        unit = ['-m', 'unittest']
        ways = {'discover': (ROOT, unit + ['discover', '-s', 'tests', '-p', 'test_offline_guard.py']),
                'dotted name': (ROOT, unit + ['tests.test_offline_guard']),
                'file path': (ROOT, unit + ['tests/test_offline_guard.py']),
                'from tests/': (TESTS, unit + ['test_offline_guard']),
                'as a script': (ROOT, ['tests/test_offline_guard.py'])}
        for way, (folder, args) in ways.items():
            with self.subTest(way=way):
                done = subprocess.run([sys.executable, '-B'] + args + ['-k', 'Installed'], cwd=str(folder),
                                      env=env, capture_output=True, text=True, timeout=60)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertIn('Ran 1 test', done.stderr)


if __name__ == '__main__':
    unittest.main()
