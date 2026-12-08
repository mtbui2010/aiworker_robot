"""GET /rgbd of the MuJoCo sim: one consistent colour + depth + camera model, checked against the scene's truth.

Real MuJoCo rendering (python with mujoco, MUJOCO_GL=egl); skips without mujoco, the robot model or robot_body.
The physics is stepped by the test (realtime=False).
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import json
import math
import os
import sys
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helper next to the tests, also under -m unittest
from body_needed import body_folder  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'sim' / 'scripts'))
os.environ.setdefault('MUJOCO_GL', 'egl')

try:
    import mujoco  # noqa: F401
    import numpy
    import scene_loader
    BODY = body_folder()
    READY = scene_loader.models_available() and BODY is not None
except ImportError:  # system python has no mujoco: the tests skip
    BODY, READY = None, False

from aiworker_robot.skills._rgbd import back_project, depth_at  # noqa: E402
from aiworker_robot.skills.scene import rgbd_shot  # noqa: E402

# A rendered surface point may be this far from the true surface: one pixel of the 640x480 head camera covers 2 mm
# at 0.8 m (fx = 416), the silhouette pixels are dropped, and float32 depth is far finer than that.
SURFACE_TOL_M = 0.003


def declaration(backend='mujoco'):
    from robot_body.unified.declaration import load_declaration
    return load_declaration(ROOT / 'robot.yaml', 'ffw_bg2', backend=backend)  # D1: the BG2 is named, the default is the SG2 now


def make_driver(**options):
    from aiworker_robot.mujoco_driver import AiworkerMujocoDriver
    options.setdefault('realtime', False)
    return AiworkerMujocoDriver(declaration(), **options)


def serve(test, driver):
    """The robot service over `driver` on a free port; the skills' scene URL points at it."""
    from aiworker_robot.service import AiworkerAPI, AiworkerService, SceneWorld
    door = AiworkerService(AiworkerAPI(declaration(), driver), SceneWorld(driver, 'workbench_pick_place', 'ffw_bg2'))
    door.start()
    test.addCleanup(door.close)
    url = 'http://127.0.0.1:%d' % door.port
    patched = mock.patch.dict(os.environ, AIWORKER_SCENE_URL=url)
    patched.start()
    test.addCleanup(patched.stop)
    return url


def get(url):
    try:
        with urllib.request.urlopen(url, timeout=30) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


def mask_of(driver, body, camera='head_cam'):
    """Pixels (v, u) that show `body`, from MuJoCo's segmentation render; the outline is dropped."""
    renderer = mujoco.Renderer(driver.model, height=480, width=640)
    try:
        renderer.enable_segmentation_rendering()
        renderer.update_scene(driver.data, camera=camera)
        segments = renderer.render()[:, :, 0]  # geom id per pixel
    finally:
        renderer.close()
    geom = int(driver.model.body_geomadr[driver.model.body(body).id])
    mask = segments == geom
    inner = mask.copy()
    for axis in (0, 1):
        for shift in (1, -1):
            inner &= numpy.roll(mask, shift, axis)  # all four neighbours show the body too
    return numpy.argwhere(inner)


def surface_distance(driver, body, points):
    """Distance of every base-frame point to the surface of `body`'s box or cylinder."""
    geom = int(driver.model.body_geomadr[driver.model.body(body).id])
    size, kind = driver.model.geom_size[geom], int(driver.model.geom_type[geom])
    local = (numpy.asarray(points) - driver.data.geom_xpos[geom]) @ driver.data.geom_xmat[geom].reshape(3, 3)
    if kind == int(mujoco.mjtGeom.mjGEOM_BOX):
        beyond = numpy.abs(local) - size
    else:  # a cylinder: radius size[0], half height size[1]
        beyond = numpy.stack([numpy.linalg.norm(local[:, :2], axis=1) - size[0],
                              numpy.abs(local[:, 2]) - size[1]], axis=1)
    outside = numpy.linalg.norm(numpy.maximum(beyond, 0.0), axis=1)
    return numpy.where(outside > 0, outside, -beyond.max(axis=1))


@unittest.skipUnless(READY, 'needs mujoco, robot_body and sim/scripts/fetch_models.sh to have run')
class Rgbd(unittest.TestCase):
    def setUp(self):
        self.driver = make_driver()
        self.addCleanup(self.driver.close)
        self.driver.step(0.5)  # the items have settled on the bench
        self.url = serve(self, self.driver)

    def points_of(self, shot, body):
        """The back-projected points of every inner pixel of `body`."""
        pixels = mask_of(self.driver, body)
        self.assertGreater(len(pixels), 100, '%s is not in the picture' % body)
        return numpy.array([back_project(u, v, depth_at(shot, u, v), shot['intrinsics'], shot['camera_pose'])
                            for v, u in pixels])

    def test_the_base_frame_of_find_and_pick_is_the_frame_of_scene_positions(self):
        # robot.yaml names no base body, so the unified kinematics (tool poses, straight lines) use the world
        self.assertEqual(mujoco.mj_name2id(self.driver.model, mujoco.mjtObj.mjOBJ_BODY, self.driver.base_name), -1)
        _, info = get(self.url + '/scene')
        numpy.testing.assert_allclose(info['items']['pick_cube']['pos'],
                                      self.driver.data.body('pick_cube').xpos, atol=0.0006)

    def test_back_projected_pixels_lie_on_the_surface_of_the_known_object(self):
        shot = rgbd_shot(camera='head_cam')
        self.assertTrue(shot['isdone'], shot['msg'])
        _, info = get(self.url + '/scene')
        for body in ('pick_cube', 'pick_cylinder', 'pick_block'):
            points = self.points_of(shot, body)
            self.assertLess(surface_distance(self.driver, body, points).max(), SURFACE_TOL_M, body)
            geom = int(self.driver.model.body_geomadr[self.driver.model.body(body).id])
            half = self.driver.model.geom_size[geom]
            half_z = half[2] if body != 'pick_cylinder' else half[1]
            centre = numpy.array(info['items'][body]['pos'])  # what GET /scene says
            # the highest points are the top face of the object
            self.assertAlmostEqual(points[:, 2].max(), centre[2] + half_z, delta=SURFACE_TOL_M, msg=body)
            # a surface point is no farther from the centre than the far corner of the object
            farthest = numpy.linalg.norm(points - centre, axis=1).max()
            self.assertLess(farthest, math.hypot(*[float(h) for h in half if h]) + SURFACE_TOL_M, body)

    def test_the_colour_picture_shows_the_same_pixels_as_the_depth(self):
        import io

        from PIL import Image
        shot = rgbd_shot()
        picture = numpy.asarray(Image.open(io.BytesIO(shot['rgb_jpeg'])).convert('RGB'), dtype=float)
        self.assertEqual(picture.shape, (480, 640, 3))
        pixels = mask_of(self.driver, 'pick_cube')  # the red cube
        red, green, blue = picture[pixels[:, 0], pixels[:, 1]].mean(axis=0)
        self.assertGreater(red, 2 * max(green, blue))

    def test_the_reply_says_what_it_is(self):
        status, body = get(self.url + '/rgbd?camera=head_cam')
        self.assertEqual(status, 200)
        self.assertEqual(sorted(body), ['camera', 'camera_pose', 'depth', 'frame', 'height', 'intrinsics',
                                        'rgb', 'sim_time', 'width'])
        self.assertEqual((body['camera'], body['width'], body['height'], body['frame']),
                         ('head_cam', 640, 480, 'base_link'))
        self.assertEqual(body['sim_time'], round(self.driver.now(), 6))
        self.assertEqual((body['depth']['encoding'], body['depth']['unit']), ('zlib+float32le', 'm'))
        focal = 240 / math.tan(math.radians(30))  # fovy 60 over 480 rows, square pixels
        self.assertAlmostEqual(body['intrinsics']['fy'], focal, places=6)
        self.assertEqual(body['intrinsics']['fx'], body['intrinsics']['fy'])
        self.assertEqual((body['intrinsics']['cx'], body['intrinsics']['cy']), (319.5, 239.5))
        rot = numpy.array(body['camera_pose']['rot'])
        numpy.testing.assert_allclose(rot.T @ rot, numpy.eye(3), atol=1e-9)
        self.assertAlmostEqual(numpy.linalg.det(rot), 1.0, places=9)

    def test_the_default_camera_is_the_one_of_the_snapshot_route_and_every_camera_answers(self):
        from robot_body.door.http_door import DEFAULT_CAMERA
        self.assertEqual(get(self.url + '/rgbd')[1]['camera'], DEFAULT_CAMERA)
        for camera in self.driver.camera_names():
            self.assertEqual(get(self.url + '/rgbd?camera=' + camera)[0], 200, camera)

    def test_a_pixel_that_sees_only_sky_has_no_depth(self):
        shot = rgbd_shot(camera='overview')
        far = max(shot['depth_m'])
        self.assertLess(far, 20.0)  # the far clipping plane (75 m) is never reported as a distance
        self.assertGreaterEqual(min(shot['depth_m']), 0.0)

    def test_an_unknown_camera_is_404(self):
        status, body = get(self.url + '/rgbd?camera=nope')
        self.assertEqual(status, 404)
        self.assertIn('nope', body['error'])

    def test_a_lost_camera_gives_no_shot(self):
        from robot_body.unified.fake import Fault
        self.driver.inject(Fault.LOST_CAMERA)
        status, body = get(self.url + '/rgbd')
        self.assertEqual(status, 503)
        self.assertIn('no frames', body['error'])

    def test_colour_depth_and_pose_come_from_one_instant_while_the_sim_moves_on(self):
        before = self.driver.rgbd('head_cam')
        draw = mujoco.Renderer.render
        head = int(self.driver.model.joint('head_joint1').qposadr[0])
        start = float(self.driver.data.qpos[head])

        def draw_then_move(renderer, *args, **kwargs):
            pixels = draw(renderer, *args, **kwargs)
            self.driver.data.qpos[head] += 0.2  # the live world moves between the two renders
            mujoco.mj_forward(self.driver.model, self.driver.data)
            return pixels

        with mock.patch.object(mujoco.Renderer, 'render', draw_then_move):
            during = self.driver.rgbd('head_cam')
        self.assertGreater(float(self.driver.data.qpos[head]), start + 0.3)  # it did move, twice
        self.assertEqual(during.pose, before.pose)
        # the GPU may differ by one grey level between two renders of the same world (measured: a few pixels)
        pixels = [numpy.frombuffer(shot.rgb, numpy.uint8).astype(int) for shot in (before, during)]
        self.assertLessEqual(numpy.abs(pixels[1] - pixels[0]).max(), 2)
        self.assertEqual(during.depth, before.depth)

    def test_the_old_camera_routes_answer_as_before(self):
        request = urllib.request.Request(self.url + '/camera/head_cam', data=b'{}', method='POST')
        with urllib.request.urlopen(request, timeout=30) as response:
            self.assertEqual(sorted(json.loads(response.read())), ['height', 'rgb', 'width'])
        with urllib.request.urlopen(self.url + '/snapshot.png?camera=head_cam', timeout=30) as response:
            self.assertEqual(response.read()[:4], b'\x89PNG')


@unittest.skipUnless(READY, 'needs mujoco, robot_body and sim/scripts/fetch_models.sh to have run')
class BaseBody(unittest.TestCase):
    """A model whose base frame IS a body: the camera pose is given in it, not in the world."""

    XML = """<mujoco><worldbody>
      <body name="base_link" pos="1 2 3" euler="0 0 90"/>
      <camera name="cam" pos="1 2 5" xyaxes="1 0 0 0 1 0" fovy="45"/>
      <geom type="plane" size="9 9 0.1" pos="0 0 1"/>
    </worldbody></mujoco>"""

    def test_the_pose_is_expressed_in_the_base_body(self):
        from aiworker_robot.mujoco_rgbd import RgbdRenderer
        model = mujoco.MjModel.from_xml_string(self.XML)
        data = mujoco.MjData(model)
        renderer = RgbdRenderer(model, 'base_link')
        self.addCleanup(renderer.close)
        shot = renderer.shot('cam', 64, 48, data)
        numpy.testing.assert_allclose(shot.pose['pos'], [0.0, 0.0, 2.0], atol=1e-9)
        # the camera looks down; its picture-right is world +x, which is base -y (the base is turned by 90 degrees)
        numpy.testing.assert_allclose(numpy.array(shot.pose['rot'])[:, 0], [0.0, -1.0, 0.0], atol=1e-9)
        numpy.testing.assert_allclose(numpy.array(shot.pose['rot'])[:, 2], [0.0, 0.0, -1.0], atol=1e-9)
        depth = numpy.frombuffer(shot.depth, '<f4')
        numpy.testing.assert_allclose(depth, 4.0, atol=0.001)  # camera at z = 5, floor at z = 1


@unittest.skipIf(BODY is None, 'needs robot_body')
class OtherBackends(unittest.TestCase):
    def test_isaac_is_refused_clearly_instead_of_serving_a_mujoco_picture(self):
        from robot_body.unified.isaac.driver import isaac_class

        from aiworker_robot.mujoco_driver import AiworkerMujocoDriver, RgbdUnsupported
        driver_class = isaac_class(AiworkerMujocoDriver)
        with self.assertRaises(RgbdUnsupported) as raised:
            driver_class.rgbd(driver_class.__new__(driver_class), 'head_cam')  # refused before anything is read
        self.assertIn('not supported', str(raised.exception))
        self.assertIn('isaac', str(raised.exception))

    def test_the_route_answers_501_for_a_backend_without_depth(self):
        from aiworker_robot.mujoco_driver import RgbdUnsupported
        from aiworker_robot.service import AiworkerService, SceneWorld

        class NoDepth:
            def camera_names(self):
                return ['head_cam']

            def rgbd(self, camera):
                raise RgbdUnsupported('depth is not supported by the isaac backend')

        door = AiworkerService(mock.Mock(), SceneWorld(NoDepth(), 'scene', 'robot'))
        door.start()
        self.addCleanup(door.close)
        status, body = get('http://127.0.0.1:%d/rgbd?camera=head_cam' % door.port)
        self.assertEqual((status, body), (501, {'error': 'depth is not supported by the isaac backend'}))


if __name__ == '__main__':
    unittest.main()
