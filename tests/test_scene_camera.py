"""POST /camera/<name> of the scene server: a JPEG as base64 in JSON; an unknown camera is a 404 JSON.

Starts the real server as a child process on a free port (needs mujoco, the robot model and EGL).
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import base64
import json
import os
import socket
import subprocess
import sys
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'sim' / 'scripts'
sys.path.insert(0, str(SCRIPTS))
os.environ.setdefault('MUJOCO_GL', 'egl')

try:
    import mujoco  # noqa: F401
    import scene_loader
    READY = scene_loader.models_available()
except ImportError:  # system python has no mujoco: the tests skip
    READY = False


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def post(url):
    request = urllib.request.Request(url, data=b'{}', method='POST')
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


@unittest.skipUnless(READY, 'needs mujoco and sim/scripts/fetch_models.sh to have run')
class SceneCameraTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        port = free_port()
        env = dict(os.environ, SCENE='workbench_pick_place', PORT=str(port), API_HOST='127.0.0.1')
        cls.proc = subprocess.Popen([sys.executable, str(SCRIPTS / 'scene_server.py')], env=env,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        cls.base = 'http://127.0.0.1:%d' % port
        for _ in range(60):  # wait up to 60 s for /health
            try:
                urllib.request.urlopen(cls.base + '/health', timeout=1)
                return
            except OSError:
                time.sleep(1)
        cls.proc.kill()
        raise RuntimeError('scene server did not start')

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        cls.proc.wait(timeout=10)

    def test_head_cam_returns_base64_jpeg_in_json(self):
        code, body = post(self.base + '/camera/head_cam')
        self.assertEqual(code, 200)
        jpeg = base64.b64decode(body['rgb'])
        self.assertEqual(jpeg[:2], b'\xff\xd8')  # JPEG start marker
        self.assertEqual((body['width'], body['height']), (640, 480))

    def test_unknown_camera_is_404_json(self):
        code, body = post(self.base + '/camera/nope')
        self.assertEqual(code, 404)
        self.assertIn('nope', body['error'])

    def test_existing_endpoints_still_work(self):
        self.assertEqual(json.loads(urllib.request.urlopen(self.base + '/health').read())['ok'], True)
        png = urllib.request.urlopen(self.base + '/snapshot.png?camera=head_cam').read()
        self.assertEqual(png[:4], b'\x89PNG')


if __name__ == '__main__':
    unittest.main()
