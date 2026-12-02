"""The scene server answers exactly the recorded replies (the contract a future robot_body HttpDoor must keep).

scene_server.py is imported with a stub scene (no mujoco, no GPU, no robot model) and a stub image library, so this
runs anywhere. tests/data/http_door_replies.json lists each request and the reply the server gave (status, content
type, body); see docs/http_door.md.
"""
import importlib.util
import json
import os
import sys
import threading
import types
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / 'sim' / 'scripts' / 'scene_server.py'
RECORDED = ROOT / 'tests' / 'data' / 'http_door_replies.json'
CAMERAS = ['overview', 'head_cam', 'wrist_l_cam', 'wrist_r_cam']


class Body:
    """What data.body(name) returns: a position."""
    xpos = (0.1, 0.2, 0.3)


class Data:
    """Stub simulation state: only the clock and the body positions the server reads."""
    time = 1.23456

    def body(self, name):
        return Body()


class Model:
    """Stub model: the server reads opt.timestep only in the physics thread, which the test never starts."""
    opt = types.SimpleNamespace(timestep=0.002)


def stub_scene_loader():
    """A scene_loader module with the five functions scene_server.py calls."""
    module = types.ModuleType('scene_loader')
    module.load_scene = lambda name: (Model(), Data())
    module.step = lambda model, data, n=1: None
    module.graspable_bodies = lambda model: {'cube': 0.12345}
    module.camera_names = lambda model: CAMERAS
    module.render = lambda model, data, camera, width, height: (camera, width, height)
    return module


class StubImage:
    """Stands for a PIL image: save() writes a fixed byte string named after the format."""

    def save(self, buffer, format, quality=None):
        buffer.write(b'STUB-' + format.encode())


def stub_pil():
    """A PIL package whose Image.fromarray returns StubImage (no numpy needed)."""
    package = types.ModuleType('PIL')
    image = types.ModuleType('PIL.Image')
    image.fromarray = lambda array: StubImage()
    package.Image = image
    return {'PIL': package, 'PIL.Image': image}


def import_server():
    """Import sim/scripts/scene_server.py as a fresh module under the stubs."""
    spec = importlib.util.spec_from_file_location('scene_server_under_test', SERVER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def ask(base, case):
    """Send one recorded request; return the reply as the plain dict the recording uses."""
    data = b'{}' if case['method'] == 'POST' else None
    request = urllib.request.Request(base + case['path'], data=data, method=case['method'])
    try:
        response = urllib.request.urlopen(request, timeout=10)
    except urllib.error.HTTPError as err:  # a 404 is a normal reply here
        response = err
    body = response.read()
    return {'status': response.status if hasattr(response, 'status') else response.code,
            'content_type': response.headers['Content-Type'], 'body': body.decode('latin-1')}


class HttpDoorParity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = {'SCENE': 'workbench_pick_place', 'ROBOT': 'ffw_bg2', 'PORT': '0'}
        modules = dict(stub_pil(), scene_loader=stub_scene_loader())
        cls.patches = [mock.patch.dict(os.environ, env), mock.patch.dict(sys.modules, modules)]
        for patch in cls.patches:
            patch.start()
        handler = import_server().Handler
        handler.log_message = lambda *args: None  # keep the test output clean
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = 'http://127.0.0.1:%d' % cls.server.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        for patch in cls.patches:
            patch.stop()

    def test_every_recorded_request_gets_its_recorded_reply(self):
        cases = json.loads(RECORDED.read_text())
        self.assertGreaterEqual(len(cases), 8)  # health, scene, snapshot x2, camera x2, two 404s
        for case in cases:
            with self.subTest(request='%s %s' % (case['method'], case['path'])):
                self.assertEqual(ask(self.base, case), case['reply'])


if __name__ == '__main__':
    unittest.main()
