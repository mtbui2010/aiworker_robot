"""GET /rgbd of the WRIST cameras of the SG2 sim link (job DE1): depth in metres, intrinsics and camera pose, the same JSON as the
BG2 scene server's; the skills `look`, `rgbd_shot` and `find` through them; 501 on the real link.

Real MuJoCo rendering (python with mujoco, MUJOCO_GL=egl, the SG2 model of sim/third_party); the sim tests skip without them.
No pick_ready pose of the SG2 exists yet (job P2), so the object tests use PROBE_POSE: the joint values of the BG2's READY_POSE in
sim/scripts/scene_loader.py applied to the SG2's joints. It is a probe that puts objects into the wrist pictures, NOT a pose of the robot.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import json
import math
import os
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helpers next to the tests, also under -m unittest
from fake_detector import FakeDetector  # noqa: E402
from real_fixture import RealServiceTest  # noqa: E402
from test_find_sim import segmentation_detector  # noqa: E402
from test_rgbd_sim import READY, mask_of, surface_distance  # noqa: E402  (also sets up the paths)

from aiworker_robot.skills._rgbd import back_project, depth_at  # noqa: E402
from aiworker_robot.skills.scene import look, rgbd_shot  # noqa: E402

if READY:
    import cv2  # first here: a test that patches sys.modules and imports cv2 inside would leave a half-removed cv2 behind
    import mujoco
    import numpy
    import scene_loader
    from aiworker_robot.real.mujoco_world import MujocoWorld
    from aiworker_robot.real.profile import load_real_profile

WRISTS = ('wrist_l_cam', 'wrist_r_cam')
PROBE_POSE = {'lift_joint': -0.10, 'head_joint1': 0.45, 'arm_l_joint2': 0.15, 'arm_l_joint4': -1.3,
              'arm_r_joint2': -0.15, 'arm_r_joint4': -1.3}  # the BG2's READY_POSE values: a probe, not an SG2 pose
LIMIT_M = 0.02  # the owner's pass mark of find (tests/test_find_sim.py)
# A wrist camera is nearer to its object (about 0.4 m) than the head camera (0.8 m) but looks at it from a slant, where one pixel
# (1 mm across) shifts the depth by about 2 mm: measured worst point 3.2 mm. A wrong unit, focal length or pose would be off by far more.
WRIST_SURFACE_TOL_M = 0.005
WRIST_SURFACE_MEDIAN_M = 0.0015  # the typical pixel is much closer than the worst one
SIM_ONLY = 'needs mujoco, robot_body and sim/scripts/fetch_models.sh to have run'


def get(url):
    """(status, body dict) of a GET; an HTTP error is an answer too."""
    try:
        with urllib.request.urlopen(url, timeout=30) as reply:
            return reply.status, json.loads(reply.read())
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read())


def put(world, body, x, y):
    """Set an item upright at (x, y) on the bench at its spawn height, at rest (an item has a free joint)."""
    joint = int(world.model.body_jntadr[world.model.body(body).id])
    at, speed = int(world.model.jnt_qposadr[joint]), int(world.model.jnt_dofadr[joint])
    with world.lock:
        world.data.qpos[at:at + 7] = [x, y, float(world.model.qpos0[at + 2]), 1.0, 0.0, 0.0, 0.0]
        world.data.qvel[speed:speed + 6] = 0.0
        mujoco.mj_forward(world.model, world.data)


def probe_world(test):
    """A MujocoWorld in PROBE_POSE with the items settled on the bench, served by the scene routes on a free port."""
    from aiworker_robot.service import AiworkerService, SceneWorld  # noqa: PLC0415
    pose = dict(load_real_profile('ffw_sg2').poses['ready'], **PROBE_POSE)
    world = MujocoWorld('sg2/workbench_pick_place', pose)
    test.addCleanup(world.close)
    world.step(600)  # the items have settled
    door = AiworkerService(mock.Mock(), SceneWorld(world, world.name, 'ffw_sg2'))  # only the scene routes are used
    door.start()
    test.addCleanup(door.close)
    url = 'http://127.0.0.1:%d' % door.port
    patched = mock.patch.dict(os.environ, AIWORKER_SCENE_URL=url)
    patched.start()
    test.addCleanup(patched.stop)
    return world, url


@unittest.skipUnless(READY, SIM_ONLY)
class WristShotOnTheSimLink(unittest.TestCase):
    """The service of `--link mujoco` (the one `make sim-sg2` runs), the robot in the profile's ready pose."""

    @classmethod
    def setUpClass(cls):
        from aiworker_robot.real.__main__ import build, parse_args  # noqa: PLC0415
        # D1: the profile is named: the suite's AIWORKER_PROFILE is the BG2's (tests/offline_guard.py), the service is the SG2's
        args = parse_args(['--port', '0', '--link', 'mujoco', '--profile', 'ffw_sg2', '--latch-dir', tempfile.mkdtemp(prefix='wrist_latch_')])
        cls.api, cls.service = build(args)
        cls.service.start()
        cls.url = 'http://127.0.0.1:%d' % cls.service.port
        cls.addClassCleanup(cls.api.close)
        cls.addClassCleanup(cls.service.close)

    def setUp(self):
        patched = mock.patch.dict(os.environ, AIWORKER_SCENE_URL=self.url)
        patched.start()
        self.addCleanup(patched.stop)

    def test_each_wrist_camera_answers_the_json_of_the_scene_servers_rgbd(self):
        for camera in WRISTS:
            with self.subTest(camera=camera):
                status, body = get(self.url + '/rgbd?camera=' + camera)
                self.assertEqual(status, 200)
                self.assertEqual(sorted(body), ['camera', 'camera_pose', 'depth', 'frame', 'height', 'intrinsics',
                                                'rgb', 'sim_time', 'width'])
                self.assertEqual((body['camera'], body['width'], body['height'], body['frame']),
                                 (camera, 640, 480, 'base_link'))
                self.assertEqual((body['depth']['encoding'], body['depth']['unit']), ('zlib+float32le', 'm'))
                focal = 240 / math.tan(math.radians(30))  # fovy 60 over 480 rows, square pixels
                self.assertAlmostEqual(body['intrinsics']['fx'], focal, places=6)
                self.assertEqual((body['intrinsics']['cx'], body['intrinsics']['cy']), (319.5, 239.5))
                rot = numpy.array(body['camera_pose']['rot'])
                numpy.testing.assert_allclose(rot.T @ rot, numpy.eye(3), atol=1e-9)

    def test_the_floor_seen_by_a_wrist_camera_lies_at_its_true_height_in_the_base_frame(self):
        # at the profile's ready pose the wrist cameras look straight down: the floor is a plane of known height
        world = self.api.link.sim_world()
        with world.lock:
            floor_in_base = -float(world.data.body('base_link').xpos[2])  # the floor is z = 0 of the world
        for camera in WRISTS:
            with self.subTest(camera=camera):
                shot = rgbd_shot(camera=camera)
                self.assertTrue(shot['isdone'], shot['msg'])
                heights = []
                for v in range(0, 480, 24):
                    for u in range(0, 640, 32):
                        metres = depth_at(shot, u, v)
                        if metres is not None and metres > 0.5:  # the robot's own hand is nearer than 0.4 m
                            heights.append(back_project(u, v, metres, shot['intrinsics'], shot['camera_pose'])[2])
                self.assertGreater(len(heights), 30, 'the camera sees no floor')
                off = numpy.abs(numpy.array(heights) - floor_in_base)
                self.assertLess(float(numpy.median(off)), 0.001)  # the floor, to the millimetre
                self.assertGreater(float((off < 0.003).mean()), 0.97)  # the rest is an edge of the robot's own hand

    def test_look_and_rgbd_shot_work_for_the_wrist_cameras_through_the_service(self):
        for camera in WRISTS:
            with self.subTest(camera=camera):
                seen = look(camera=camera)
                self.assertTrue(seen['isdone'], seen)
                self.assertEqual((seen['width'], seen['height']), (640, 480))
                shot = rgbd_shot(camera=camera)
                self.assertTrue(shot['isdone'], shot['msg'])
                self.assertEqual(len(shot['depth_m']), 640 * 480)
                self.assertTrue(shot['rgb_jpeg'].startswith(b'\xff\xd8'))

    def test_the_metres_of_rgbd_become_the_millimetres_of_the_depth_tile(self):
        from aiworker_robot.depth_codecs import decode_depth_compressed  # noqa: PLC0415
        shot = rgbd_shot(camera='wrist_l_cam')
        metres = numpy.array(shot['depth_m'], numpy.float32).reshape(480, 640)
        sent = numpy.round(metres * 1000).astype(numpy.uint16)  # what a publisher of the tile's topic writes
        ok, png = cv2.imencode('.png', sent)
        self.assertTrue(ok)
        frame = decode_depth_compressed(SimpleNamespace(format='16UC1; png compressed ', data=png.tobytes()))
        self.assertTrue(frame['isdone'], frame)
        numpy.testing.assert_allclose(frame['im'] / 1000.0, metres, atol=0.0006)  # within the rounding to one millimetre

    def test_an_unknown_camera_is_404_and_absent(self):
        self.assertEqual(get(self.url + '/rgbd?camera=wrist_x_cam')[0], 404)
        self.assertEqual(rgbd_shot(camera='wrist_x_cam')['code'], 'absent')


@unittest.skipUnless(READY, SIM_ONLY)
class WristObjectAtAKnownDistance(unittest.TestCase):
    """A wrist camera in PROBE_POSE sees an item of the bench: its pixels lie on the item's surface, to the millimetre."""

    def setUp(self):
        self.world, self.url = probe_world(self)

    def points_of(self, body, camera):
        shot = rgbd_shot(camera=camera)
        self.assertTrue(shot['isdone'], shot['msg'])
        pixels = mask_of(self.world, body, camera)
        self.assertGreater(len(pixels), 100, '%s is not in the picture of %s' % (body, camera))
        points = numpy.array([back_project(u, v, depth_at(shot, u, v), shot['intrinsics'], shot['camera_pose'])
                              for v, u in pixels])
        return shot, points

    def assert_on_surface(self, points):
        """Every back-projected point of the block lies on the block's surface (worst and typical distance)."""
        off = surface_distance(self.world, 'pick_block', points)
        self.assertLess(float(off.max()), WRIST_SURFACE_TOL_M)
        self.assertLess(float(numpy.median(numpy.abs(off))), WRIST_SURFACE_MEDIAN_M)

    def test_the_left_wrist_sees_the_block_at_its_true_distance(self):
        shot, points = self.points_of('pick_block', 'wrist_l_cam')
        self.assert_on_surface(points)
        centre = numpy.array(self.world.items()['pick_block']['pos'])
        eye = numpy.array(shot['camera_pose']['pos'])
        # the metres are real: the block is about 0.4 m from the camera (measured in the probe, see the report)
        self.assertAlmostEqual(float(numpy.linalg.norm(points.mean(axis=0) - eye)), float(numpy.linalg.norm(centre - eye)), delta=0.03)

    def test_the_right_wrist_sees_the_block_put_on_its_side_of_the_bench(self):
        put(self.world, 'pick_block', 0.82, -0.30)  # the mirror of the left block, in front of the right hand
        self.world.step(150)
        _shot, points = self.points_of('pick_block', 'wrist_r_cam')
        self.assert_on_surface(points)


@unittest.skipUnless(READY, SIM_ONLY)
class WristFind(unittest.TestCase):
    """find through a wrist camera with a fake detector (boxes from a segmentation render): the object's centre within 2 cm."""

    def setUp(self):
        self.world, self.url = probe_world(self)
        self.truth = self.world.items()

    def find(self, camera, name='block'):
        scene = SimpleNamespace(model=self.world.model, data=self.world.data, _lock=self.world.lock)
        FakeDetector(segmentation_detector(scene, camera)).install(self)
        from aiworker_robot.skills.find import find  # noqa: PLC0415
        return find(inputs=name, camera=camera, look_down=False)

    def test_find_locates_the_block_through_the_left_wrist_camera(self):
        out = self.find('wrist_l_cam')
        self.assertTrue(out['isdone'], out)
        entry = out['ins']['block']
        self.assertEqual((entry['source'], entry['body']), ('vision', 'pick_block'))
        error = math.dist(entry['loc_3d'], self.truth['pick_block']['pos'])
        self.assertLess(error, LIMIT_M, entry)

    def test_find_locates_the_block_through_the_right_wrist_camera(self):
        put(self.world, 'pick_block', 0.82, -0.30)
        self.world.step(150)
        self.truth = self.world.items()
        out = self.find('wrist_r_cam')
        self.assertTrue(out['isdone'], out)
        self.assertLess(math.dist(out['ins']['block']['loc_3d'], self.truth['pick_block']['pos']), LIMIT_M, out)

    def test_find_with_nothing_in_the_picture_says_not_found_and_never_the_truth(self):
        out = self.find('wrist_r_cam', 'block')  # the right hand's picture has only the target mat (see the probe)
        self.assertFalse(out['isdone'], out)
        self.assertIn('not found', out['msg'])
        self.assertNotIn('ground truth', out['msg'])


class RealLinkHasNoDepth(RealServiceTest):
    """On the robot GET /rgbd stays 501 `unsupported` for every camera; docs/real_robot.md writes down how it would be served."""

    def get(self, path):
        try:
            with urllib.request.urlopen(self.url + path, timeout=10) as reply:
                return reply.status, reply.read()
        except urllib.error.HTTPError as err:
            return err.code, err.read()

    def test_rgbd_of_the_head_and_both_wrist_cameras_says_unsupported(self):
        for camera in ('head_cam', 'wrist_l_cam', 'wrist_r_cam'):
            with self.subTest(camera=camera):
                status, body = self.get('/rgbd?camera=' + camera)
                self.assertEqual(status, 501)
                self.assertIn('unsupported', json.loads(body)['error'])

    def test_the_skill_reports_unsupported_for_a_wrist_camera_not_an_empty_shot(self):
        for camera in ('wrist_l_cam', 'wrist_r_cam'):
            shot = rgbd_shot(camera=camera)
            self.assertFalse(shot['isdone'], shot)
            self.assertEqual(shot['code'], 'unsupported')

    def test_the_decision_is_written_down_and_marked_not_done(self):
        text = (Path(__file__).resolve().parents[1] / 'docs' / 'real_robot.md').read_text(encoding='utf-8')
        self.assertIn('/camera_left/camera_left/depth/image_rect_raw', text)
        self.assertIn('NOT done', text)


if __name__ == '__main__':
    unittest.main()
