"""The scene server (now robot_body's HttpDoor) answers exactly the recorded replies.

scene_server.py is imported with a stub scene (no mujoco, no GPU, no robot model) and a stub image library, so this
runs anywhere; robot_body must be importable (PYTHONPATH or ROBOT_BODY_DIR). Two recordings, both made from the
scene server BEFORE it used the door (see docs/http_door.md):
- tests/data/http_door_replies.json: stub scene, exact bytes (status, content type, body);
- tests/data/http_door_real_replies.json: the REAL scene (container run on port 9111), compared field by field:
  JSON bodies exactly (sim_time ignored), images by magic bytes and PNG size.
"""
import importlib.util
import json
import os
import struct
import sys
import types
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock


import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).parent))  # the helper next to the tests, also under `-m unittest tests.<module>`
from body_needed import needs_body  # noqa: E402
ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / 'sim' / 'scripts' / 'scene_server.py'
RECORDED = ROOT / 'tests' / 'data' / 'http_door_replies.json'
REAL = ROOT / 'tests' / 'data' / 'http_door_real_replies.json'
CAMERAS = ['overview', 'head_cam', 'wrist_l_cam', 'wrist_r_cam']
PNG_MAGIC = bytes.fromhex('89504e470d0a1a0a')


class Body:
    """What data.body(name).xpos is: a position."""

    def __init__(self, pos=(0.1, 0.2, 0.3)):
        self.xpos = pos


class Data:
    """Stub simulation state: only the clock and the body positions the server reads."""
    time = 1.23456

    def __init__(self, positions=None):
        self.positions = positions or {}

    def body(self, name):
        return Body(self.positions[name]) if name in self.positions else Body()


class Model:
    """Stub model: the server reads opt.timestep only in the physics thread, which the test never starts."""
    opt = types.SimpleNamespace(timestep=0.002)


class StubRgb:
    """Stands for the numpy array render() returns: only tobytes() is used (a black frame)."""

    def __init__(self, width, height):
        self.width, self.height = width, height

    def tobytes(self):
        return bytes(self.width * self.height * 3)


def stub_scene_loader(masses=None, positions=None):
    """A scene_loader module with the five functions scene_server.py calls."""
    module = types.ModuleType('scene_loader')
    module.load_scene = lambda name: (Model(), Data(positions))
    module.step = lambda model, data, n=1: None
    module.graspable_bodies = lambda model: masses or {'cube': 0.12345}
    module.camera_names = lambda model: CAMERAS
    module.render = lambda model, data, camera, width, height: StubRgb(width, height)
    return module


class StubImage:
    """Stands for a PIL image: save() writes a fixed byte string named after the format."""

    def __init__(self, size=None):
        self.size = size

    def save(self, buffer, format, quality=None):
        buffer.write(b'STUB-' + format.encode())


class FormatImage(StubImage):
    """Writes the first bytes of a real PNG (magic and IHDR size) or JPEG, as PIL would."""

    def save(self, buffer, format, quality=None):
        if format == 'PNG':
            buffer.write(PNG_MAGIC + struct.pack('>I4sII', 13, b'IHDR', *self.size))
        else:
            buffer.write(b'\xff\xd8\xff')


def stub_pil(image_class=StubImage):
    """A PIL package whose Image.frombytes returns image_class (no numpy needed)."""
    package = types.ModuleType('PIL')
    image = types.ModuleType('PIL.Image')
    image.frombytes = lambda mode, size, raw: image_class(size)
    package.Image = image
    return {'PIL': package, 'PIL.Image': image}


def import_server():
    """Import sim/scripts/scene_server.py as a fresh module under the stubs."""
    spec = importlib.util.spec_from_file_location('scene_server_under_test', SERVER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def ask(base, case):
    """Send one recorded request; return (status, content type, body bytes)."""
    data = b'{}' if case['method'] == 'POST' else None
    request = urllib.request.Request(base + case['path'], data=data, method=case['method'])
    try:
        response = urllib.request.urlopen(request, timeout=10)
    except urllib.error.HTTPError as err:  # a 404 is a normal reply here
        response = err
    return response.code, response.headers['Content-Type'], response.read()


class DoorServer:
    """Imports scene_server under stubs and serves its door on a free port until close()."""

    def __init__(self, loader, pil):
        env = {'SCENE': 'workbench_pick_place', 'ROBOT': 'ffw_bg2', 'PORT': '0'}
        modules = dict(pil, scene_loader=loader)
        self.patches = [mock.patch.dict(os.environ, env), mock.patch.dict(sys.modules, modules)]
        for patch in self.patches:
            patch.start()
        self.door = import_server().build_door(host='127.0.0.1', port=0)  # what main() serves
        self.door.start()
        self.base = 'http://127.0.0.1:%d' % self.door.port

    def close(self):
        self.door.close()
        for patch in self.patches:
            patch.stop()


@needs_body  # the Makefile / door needs robot_body: one clear skip, a failure under REQUIRE_ROBOT_BODY=1
class HttpDoorParity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = DoorServer(stub_scene_loader(), stub_pil())

    @classmethod
    def tearDownClass(cls):
        cls.server.close()

    def test_every_recorded_request_gets_its_recorded_reply(self):
        cases = json.loads(RECORDED.read_text())
        self.assertGreaterEqual(len(cases), 8)  # health, scene, snapshot x2, camera x2, two 404s
        for case in cases:
            with self.subTest(request='%s %s' % (case['method'], case['path'])):
                status, content_type, body = ask(self.server.base, case)
                reply = {'status': status, 'content_type': content_type, 'body': body.decode('latin-1')}
                self.assertEqual(reply, case['reply'])


@needs_body  # the Makefile / door needs robot_body: one clear skip, a failure under REQUIRE_ROBOT_BODY=1
class RealRecordingParity(unittest.TestCase):
    """The recording of the real scene: the same requests give the same status, type, JSON and image format."""

    @classmethod
    def setUpClass(cls):
        cls.cases = json.loads(REAL.read_text())
        scene = json.loads(next(c for c in cls.cases if c['path'] == '/scene')['reply']['body'])
        masses = {name: item['mass_kg'] for name, item in scene['items'].items()}
        positions = {name: tuple(item['pos']) for name, item in scene['items'].items()}
        cls.server = DoorServer(stub_scene_loader(masses, positions), stub_pil(FormatImage))

    @classmethod
    def tearDownClass(cls):
        cls.server.close()

    @staticmethod
    def summary(status, content_type, body):
        """The comparable form of a reply, the one record_replies.py writes."""
        reply = {'status': status, 'content_type': content_type}
        if content_type == 'application/json':
            parsed = json.loads(body)
            if 'rgb' in parsed:  # a JPEG in base64: keep only its magic bytes, as the recorder does
                import base64
                parsed['rgb'] = 'jpeg:' + base64.b64decode(parsed['rgb'])[:3].hex()
            parsed.pop('sim_time', None)  # the clock differs from run to run
            reply['body'] = parsed
        else:
            reply['body_magic'] = body[:8].hex()
            reply['png_size_wh'] = list(struct.unpack('>II', body[16:24]))
        return reply

    def test_real_recording_has_every_route(self):
        paths = {case['path'] for case in self.cases}
        for wanted in ('/health', '/scene', '/snapshot.png', '/camera/head_cam', '/camera/nope', '/nothing'):
            self.assertIn(wanted, paths)

    def test_every_real_reply_is_reproduced(self):
        for case in self.cases:
            with self.subTest(request='%s %s' % (case['method'], case['path'])):
                got = self.summary(*ask(self.server.base, case))
                want = dict(case['reply'])
                if 'body' in want and want['content_type'] == 'application/json':
                    want['body'] = json.loads(want['body'])
                    want['body'].pop('sim_time', None)
                self.assertEqual(got, want)


if __name__ == '__main__':
    unittest.main()
