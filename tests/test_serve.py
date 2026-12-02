"""The launcher: python -m aiworker_robot.serve starts robot_agent's API with the two skills and four cameras."""
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path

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
        self.assertEqual({s['name'] for s in get(self.base + '/skills')}, {'scene_info', 'look'})

    def test_connects_lists_the_three_cameras(self):
        names = {c['name'] for c in get(self.base + '/connects')}
        self.assertEqual(names, {'overview', 'head_cam', 'wrist_l_cam', 'wrist_r_cam'})


if __name__ == '__main__':
    unittest.main()
