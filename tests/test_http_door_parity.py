"""The scene server (now the unified robot service) still answers exactly the recorded replies.

scene_server.py is imported with a stub robot (FakeDriver: no mujoco, no GPU, no robot model) and a stub image library,
so this runs anywhere; robot_body must be importable (PYTHONPATH or ROBOT_BODY_DIR). Two recordings, both made from the
scene server BEFORE it used the door (see docs/http_door.md):
- tests/data/http_door_replies.json: stub scene, exact bytes (status, content type, body);
- tests/data/http_door_real_replies.json: the REAL scene (container run on port 23021), compared field by field:
  JSON bodies exactly (sim_time ignored), images by magic bytes and PNG size.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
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
UNIFIED_HEALTH_KEYS = {'state_age_s', 'camera_age_s', 'estopped', 'mode', 'unsupported'}  # `ok` was there already


def stub_driver(masses=None, positions=None):
    """robot_body's FakeDriver with the world the scene routes read (names, items, black frames, a clock)."""
    from robot_body.unified.capabilities.camera import CameraFrame
    from robot_body.unified.declaration import load_declaration
    from robot_body.unified.fake import FakeDriver
    masses, positions = masses or {'cube': 0.12345}, positions or {}

    class World(FakeDriver):
        def camera_names(self):
            return CAMERAS

        def items(self):
            return {name: {'mass_kg': mass, 'pos': positions.get(name, (0.1, 0.2, 0.3))}
                    for name, mass in masses.items()}

        def frame(self, name):
            return CameraFrame(name, 640, 480, 'rgb8', bytes(640 * 480 * 3), self.now())

    world = World(load_declaration(ROOT / 'robot.yaml', 'ffw_bg2', backend='fake'))  # D1: the BG2 is named, the default is the SG2 now
    world.step(1.23456)  # the clock the recording was made with
    return world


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

    def __init__(self, driver, pil):
        # before the patch: patch.dict(sys.modules) forgets what is first imported under it, and a second copy of
        # robot_body.unified in later tests would no longer recognise its own classes
        importlib.import_module('aiworker_robot.service')
        env = {'SCENE': 'workbench_pick_place', 'ROBOT': 'ffw_bg2', 'PORT': '0'}
        self.patches = [mock.patch.dict(os.environ, env), mock.patch.dict(sys.modules, pil)]
        for patch in self.patches:
            patch.start()
        server = import_server()
        server.build_driver = lambda: driver  # the real one needs mujoco and the robot model
        self.door = server.build_door(host='127.0.0.1', port=0)  # what main() serves
        self.door.start()
        self.base = 'http://127.0.0.1:%d' % self.door.port

    def close(self):
        self.door.close()
        self.door.api.close()
        for patch in self.patches:
            patch.stop()


@needs_body  # the Makefile / door needs robot_body: one clear skip, a failure under REQUIRE_ROBOT_BODY=1
class HttpDoorParity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = DoorServer(stub_driver(), stub_pil())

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
                if case['path'] == '/health':
                    self.assert_health(reply, case['reply'])
                else:
                    self.assertEqual(reply, case['reply'])

    def assert_health(self, reply, recorded):
        """Every recorded value is still there; the unified keys were added (deliberate, docs/CHANGELOG)."""
        self.assertEqual((reply['status'], reply['content_type']), (recorded['status'], recorded['content_type']))
        got, was = json.loads(reply['body']), json.loads(recorded['body'])
        self.assertEqual({key: got[key] for key in was}, was)
        self.assertEqual(set(got) - set(was), UNIFIED_HEALTH_KEYS)


@needs_body  # the Makefile / door needs robot_body: one clear skip, a failure under REQUIRE_ROBOT_BODY=1
class RealRecordingParity(unittest.TestCase):
    """The recording of the real scene: the same requests give the same status, type, JSON and image format."""

    @classmethod
    def setUpClass(cls):
        cls.cases = json.loads(REAL.read_text())
        scene = json.loads(next(c for c in cls.cases if c['path'] == '/scene')['reply']['body'])
        masses = {name: item['mass_kg'] for name, item in scene['items'].items()}
        positions = {name: tuple(item['pos']) for name, item in scene['items'].items()}
        cls.server = DoorServer(stub_driver(masses, positions), stub_pil(FormatImage))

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
                if case['path'] == '/health':
                    self.assertEqual(set(got['body']) - set(want['body']), UNIFIED_HEALTH_KEYS)
                    got['body'] = {key: got['body'][key] for key in want['body']}
                self.assertEqual(got, want)


if __name__ == '__main__':
    unittest.main()
