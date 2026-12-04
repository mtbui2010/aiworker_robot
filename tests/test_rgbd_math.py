"""Pixel + depth -> base-frame point, and the skills' client of GET /rgbd. Stdlib only: no mujoco, no server."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import base64
import io
import json
import math
import struct
import unittest
import urllib.error
import zlib
from unittest import mock

from robot_body.skill import client as shared_client

from aiworker_robot.skills import _rgbd, scene
from aiworker_robot.skills._rgbd import back_project, depth_at

INTRINSICS = {'fx': 100.0, 'fy': 200.0, 'cx': 1.0, 'cy': 0.5}
IDENTITY = {'pos': [0.0, 0.0, 0.0], 'rot': [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]}
# a camera 1.5 m up looking along base +x: optical x = base -y, optical y = base -z, optical z = base +x
FORWARD = {'pos': [0.1, 0.0, 1.5], 'rot': [[0.0, 0.0, 1.0], [-1.0, 0.0, 0.0], [0.0, -1.0, 0.0]]}


def reply(depths, width=3, height=2):
    """A GET /rgbd body with these depths (row-major, top row first)."""
    raw = struct.pack('<%df' % len(depths), *depths)
    return {'camera': 'head_cam', 'width': width, 'height': height, 'sim_time': 1.5, 'frame': 'base_link',
            'rgb': base64.b64encode(b'jpeg').decode(), 'intrinsics': INTRINSICS, 'camera_pose': IDENTITY,
            'depth': {'encoding': 'zlib+float32le', 'unit': 'm',
                      'data': base64.b64encode(zlib.compress(raw)).decode()}}


class BackProject(unittest.TestCase):
    def assert_point(self, got, wanted):
        for a, b in zip(got, wanted):
            self.assertAlmostEqual(a, b, places=9, msg='%s != %s' % (got, wanted))

    def test_the_principal_point_lies_on_the_optical_axis(self):
        self.assert_point(back_project(1.0, 0.5, 2.0, INTRINSICS, IDENTITY), [0.0, 0.0, 2.0])

    def test_depth_is_along_the_optical_axis_not_along_the_ray(self):
        # 50 px right and 100 px down at 2 m: x = 50 / 100 * 2, y = 100 / 200 * 2, z stays 2
        self.assert_point(back_project(51.0, 100.5, 2.0, INTRINSICS, IDENTITY), [1.0, 1.0, 2.0])

    def test_the_camera_pose_turns_and_moves_the_point_into_the_base_frame(self):
        self.assert_point(back_project(51.0, 100.5, 2.0, INTRINSICS, FORWARD), [2.1, -1.0, 0.5])

    def test_no_measurement_is_refused_instead_of_giving_a_point(self):
        for depth in (0.0, -1.0, math.nan, math.inf, None):
            with self.assertRaises(ValueError):
                back_project(1.0, 0.5, depth, INTRINSICS, IDENTITY)


class DepthAt(unittest.TestCase):
    SHOT = {'width': 3, 'height': 2, 'depth_m': [1.0, 2.0, 3.0, 4.0, 0.0, 6.0]}

    def test_the_nearest_pixel_is_read_row_by_row(self):
        self.assertEqual(depth_at(self.SHOT, 2, 0), 3.0)
        self.assertEqual(depth_at(self.SHOT, 0.4, 0.6), 4.0)

    def test_a_pixel_without_a_measurement_or_outside_the_picture_has_none(self):
        for u, v in ((1, 1), (-1, 0), (3, 0), (0, 2)):
            self.assertIsNone(depth_at(self.SHOT, u, v), (u, v))


class Client(unittest.TestCase):
    def test_the_shot_is_decoded_into_metres_and_picture_bytes(self):
        with mock.patch.object(scene.MotionClient, '_request', return_value=reply([1.0, 2.0, 3.0, 4.0, 0.0, 6.0])) as call:
            shot = scene.rgbd_shot(camera='head_cam')
        call.assert_called_once_with('/rgbd?camera=head_cam', None)
        self.assertTrue(shot['isdone'], shot)
        self.assertEqual(list(shot['depth_m']), [1.0, 2.0, 3.0, 4.0, 0.0, 6.0])
        self.assertEqual(shot['rgb_jpeg'], b'jpeg')
        self.assertEqual((shot['width'], shot['height'], shot['sim_time'], shot['frame']), (3, 2, 1.5, 'base_link'))
        self.assertEqual((shot['intrinsics'], shot['camera_pose']), (INTRINSICS, IDENTITY))

    def test_a_depth_that_does_not_fit_the_picture_fails(self):
        with mock.patch.object(scene.MotionClient, '_request', return_value=reply([1.0, 2.0])):
            shot = scene.rgbd_shot()
        self.assertFalse(shot['isdone'])
        self.assertIn('depth', shot['msg'])

    def test_an_unknown_encoding_fails(self):
        body = reply([1.0] * 6)
        body['depth']['encoding'] = 'png16'
        with mock.patch.object(scene.MotionClient, '_request', return_value=body):
            shot = scene.rgbd_shot()
        self.assertFalse(shot['isdone'])
        self.assertIn('png16', shot['msg'])

    def test_the_servers_reason_for_a_refusal_is_passed_on(self):
        refusal = urllib.error.HTTPError('u', 501, 'Not Implemented', {},
                                         io.BytesIO(json.dumps({'error': 'not supported: isaac'}).encode()))
        with mock.patch.object(shared_client._OPENER, 'open', side_effect=refusal):
            shot = scene.rgbd_shot()
        self.assertEqual(shot, {'isdone': False, 'ok': False, 'code': 'unsupported',
                                'msg': 'camera head_cam: HTTP 501: not supported: isaac'})

    def test_a_server_that_is_down_fails_without_raising(self):
        with mock.patch.object(shared_client._OPENER, 'open', side_effect=urllib.error.URLError('refused')):
            shot = scene.rgbd_shot()
        self.assertFalse(shot['isdone'])
        self.assertIn('not reachable', shot['msg'])
        self.assertEqual(shot['code'], 'hw_fault')

    def test_decode_depth_reads_little_endian_float32(self):
        packed = reply([0.25] * 6)['depth']
        self.assertEqual(list(_rgbd.decode_depth(packed, 3, 2)), [0.25] * 6)


if __name__ == '__main__':
    unittest.main()
