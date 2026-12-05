"""GET /rgbd and scene.rgbd_shot() to the byte, recorded before the code moved to robot_body.

A made-up shot stands in for the renderer: no mujoco. Needs robot_body and PIL.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import base64
import importlib.util
import json
import struct
import sys
import types
import unittest
import urllib.error
import urllib.request
import zlib
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helper next to the tests, also under -m unittest
from body_needed import body_folder  # noqa: E402

READY = body_folder() is not None and importlib.util.find_spec('PIL') is not None
DEPTH = struct.pack('<6f', 1.0, 2.0, 3.0, 4.0, 0.0, 6.0)
RGB = bytes(range(18))  # 3x2 rgb8
INTRINSICS = {'fx': 10.0, 'fy': 11.0, 'cx': 1.0, 'cy': 0.5}
POSE = {'pos': [1.0, 2.0, 3.0], 'rot': [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]}
SHOT = types.SimpleNamespace(camera='head_cam', width=3, height=2, rgb=RGB, depth=DEPTH, intrinsics=INTRINSICS,
                             pose=POSE, t=1.23456789)


class Driver:
    """What the route needs of a driver; `fail` is raised instead of a shot."""

    base_name = 'base_link'
    fail = None

    def camera_names(self):
        return ['head_cam']

    def rgbd(self, camera):
        if self.fail:
            raise self.fail
        return SHOT


@unittest.skipUnless(READY, 'needs robot_body and PIL')
class RouteAsToday(unittest.TestCase):
    def setUp(self):
        from aiworker_robot.service import AiworkerService, SceneWorld
        self.driver = Driver()
        door = AiworkerService(types.SimpleNamespace(driver=self.driver), SceneWorld(self.driver, 'scene', 'robot'))
        door.start()
        self.addCleanup(door.close)
        self.url = 'http://127.0.0.1:%d' % door.port

    def get(self, path):
        try:
            with urllib.request.urlopen(self.url + path, timeout=30) as response:
                return response.status, json.loads(response.read())
        except urllib.error.HTTPError as err:
            return err.code, json.loads(err.read())

    def test_the_reply_body(self):
        from robot_body.backend.mujoco import RgbFrame
        from robot_body.door.http_door import pil_encode
        status, body = self.get('/rgbd?camera=head_cam')
        self.assertEqual(status, 200)
        jpeg = pil_encode(RgbFrame(RGB, 3, 2), 'JPEG')
        self.assertEqual(body, {
            'camera': 'head_cam', 'width': 3, 'height': 2, 'sim_time': 1.234568, 'frame': 'base_link',
            'rgb': base64.b64encode(jpeg).decode('ascii'),
            'depth': {'encoding': 'zlib+float32le', 'unit': 'm',
                      'data': base64.b64encode(zlib.compress(DEPTH, 1)).decode('ascii')},
            'intrinsics': INTRINSICS, 'camera_pose': POSE})

    def test_the_skill_reads_it_back(self):
        from aiworker_robot.skills.scene import rgbd_shot
        with mock.patch.dict('os.environ', AIWORKER_SCENE_URL=self.url):
            shot = rgbd_shot(camera='head_cam')
        self.assertEqual(list(shot), ['camera', 'width', 'height', 'sim_time', 'frame', 'intrinsics', 'camera_pose',
                                      'rgb_jpeg', 'depth_m', 'isdone', 'msg', 'ok', 'code'])
        self.assertEqual(list(shot['depth_m']), [1.0, 2.0, 3.0, 4.0, 0.0, 6.0])
        self.assertEqual(shot['rgb_jpeg'][:2], b'\xff\xd8')
        self.assertEqual((shot['msg'], shot['isdone'], shot['code']), ('RGB-D of head_cam', True, ''))

    def test_the_refusals(self):
        self.assertEqual(self.get('/rgbd?camera=nope'), (404, {'error': "unknown camera 'nope'"}))
        self.driver.fail = KeyError('head_cam')
        self.assertEqual(self.get('/rgbd?camera=head_cam'), (404, {'error': "unknown camera 'head_cam'"}))
        self.driver.fail = NotImplementedError('no depth here')
        self.assertEqual(self.get('/rgbd?camera=head_cam'), (501, {'error': 'no depth here'}))


if __name__ == '__main__':
    unittest.main()
