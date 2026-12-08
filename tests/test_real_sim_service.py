"""The ONE motion service (aiworker_robot/real/) on the SG2 in MuJoCo (--link mujoco): the same arm, move, step clip, limits
and stop as on the robot, plus the scene routes (/scene, /rgbd, /camera/<name>.png) that only a sim can answer.

The sim python (mujoco, the robot model of sim/third_party) is needed; without it these tests skip. The physics runs in real
time, so a move of the service takes about its planned seconds: every move here is a few hundredths of a radian.
The service on a real link answers the same scene routes with 501 (tests/test_real_scene_routes.py).
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import base64
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

os.environ.setdefault('MUJOCO_GL', 'egl')  # headless rendering; set before mujoco is imported
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'sim' / 'scripts'))  # scene_loader

from aiworker_robot.real.profile import load_real_profile
from aiworker_robot.skills._motion_client import MotionClient

try:
    import mujoco  # noqa: F401
    import scene_loader
    READY = scene_loader.models_available()
except ImportError:  # the system python has no mujoco
    READY = False

try:
    import PIL  # noqa: F401
    HAVE_PIL = True
except ImportError:  # /rgbd and /snapshot.png encode a JPEG or PNG with PIL
    HAVE_PIL = False

PNG_SIGNATURE = b'\x89PNG\r\n\x1a\n'
CAMERAS = ('head_cam', 'wrist_l_cam', 'wrist_r_cam', 'overview')


def fetch(url, path):
    """(status, body bytes) of a GET; an HTTP error is an answer too."""
    try:
        with urllib.request.urlopen(url + path, timeout=30) as reply:
            return reply.status, reply.read()
    except urllib.error.HTTPError as err:
        return err.code, err.read()


@unittest.skipUnless(READY, 'needs the sim python (mujoco) and sim/scripts/fetch_models.sh to have run')
class SimService(unittest.TestCase):
    """One service on one MujocoLink for the whole class (compiling the scene takes seconds)."""

    @classmethod
    def setUpClass(cls):
        from aiworker_robot.real.__main__ import build, parse_args
        cls.latch = Path(tempfile.mkdtemp(prefix='sim_latch_'))
        # D1: the profile is named: the suite's AIWORKER_PROFILE is the BG2's (tests/offline_guard.py), the service is the SG2's
        args = parse_args(['--port', '0', '--link', 'mujoco', '--profile', 'ffw_sg2', '--latch-dir', str(cls.latch)])
        cls.api, cls.service = build(args)
        cls.service.start()
        cls.url = 'http://127.0.0.1:%d' % cls.service.port
        cls.profile = load_real_profile('ffw_sg2')
        cls.addClassCleanup(cls.api.close)
        cls.addClassCleanup(cls.service.close)

    def setUp(self):
        os.environ['AIWORKER_SCENE_URL'] = self.url  # the skills' client finds the service here
        self.client = MotionClient(self.url)
        self.assertTrue(self.api.arm()['success'])
        self.addCleanup(self.api.disarm)

    def joint(self, name):
        return self.client.joint_state()[name]

    # ----- the robot behind the safety layer -----
    def test_it_starts_disarmed_and_says_it_is_the_mujoco_link(self):
        self.api.disarm()
        self.assertFalse(json.loads(fetch(self.url, '/safety')[1])['armed'])
        self.assertEqual(self.client.capabilities()['backend'], 'mujoco')
        self.assertTrue(self.client.health()['ok'])

    def test_the_state_has_every_joint_of_the_profile_the_fingers_too(self):
        # the SG2 profile states the finger angles (assumed, P2), so the service reports the fingers (B1)
        self.assertEqual(set(self.client.joint_state()), set(self.profile.joint_names()))
        self.assertEqual(len(self.profile.joint_names()), 19)

    def test_a_joint_move_arrives_at_the_measured_target(self):
        start = self.joint('arm_l_joint2')
        reply = self.client.move_joints({'arm_l_joint2': start + 0.05})
        self.assertTrue(reply['success'], reply)
        self.assertAlmostEqual(self.joint('arm_l_joint2'), start + 0.05, delta=0.02)

    def test_a_big_step_is_clipped_and_the_service_says_the_target_was_not_reached(self):
        start = self.joint('arm_r_joint1')
        reply = self.client.move_joints({'arm_r_joint1': start + 0.4})
        self.assertFalse(reply['success'], reply)
        self.assertIn('step', reply['message'])
        self.assertAlmostEqual(self.joint('arm_r_joint1'), start + 0.1, delta=0.02)  # one step of 0.1 rad was made

    def test_a_target_past_the_limit_is_refused_and_nothing_moves(self):
        before = self.joint('head_joint2')
        reply = self.client.move_joints({'head_joint2': 0.9})  # the limit is 0.35
        self.assertEqual((reply['success'], reply['status'], reply['code']), (False, 'rejected', 'unreachable'))
        self.assertAlmostEqual(self.joint('head_joint2'), before, delta=0.005)

    def test_a_disarmed_service_refuses_to_move(self):
        self.api.disarm()
        reply = self.client.move_joints({'head_joint1': 0.05})
        self.assertEqual(reply['status'], 'rejected')

    def test_stop_cancels_a_running_move_and_the_arm_holds(self):
        start = self.joint('arm_l_joint3')
        box = {}
        mover = threading.Thread(target=lambda: box.update(reply=MotionClient(self.url).move_joints(
            {'arm_l_joint3': start + 0.1}, speed_scale=0.2)), daemon=True)  # 0.1 rad at 0.06 rad/s: some 1.7 s
        mover.start()
        time.sleep(0.5)
        self.assertTrue(self.api.stop()['success'])
        mover.join(10)
        self.assertEqual(box['reply']['status'], 'canceled', box)
        held = self.joint('arm_l_joint3')
        time.sleep(0.4)
        self.assertAlmostEqual(self.joint('arm_l_joint3'), held, delta=0.005)
        self.assertLess(held, start + 0.09)

    def test_a_gripper_command_moves_the_finger_on_the_sim_link(self):
        # the SG2 profile states the finger angles (assumed), and the sim link is not the robot's hardware: it moves (B1)
        reply = self.client.move_gripper('left', 0.1)  # 0.078 rad from open: inside one 0.1 rad step
        self.assertTrue(reply['success'], reply)
        self.assertAlmostEqual(reply['final']['left'], 0.1, delta=0.003)
        self.assertGreater(self.joint('gripper_l_joint1'), 0.05)
        self.assertTrue(self.client.move_gripper('left', 0.1076)['success'])  # open again for the tests after this one

    # ----- the world: base, cameras, scene routes -----
    def test_the_base_is_welded(self):
        world = self.api.link.sim_world()
        with world.lock:
            model, data = world.model, world.data
            names = [model.joint(i).name for i in range(model.njnt)]
            free_bodies = [model.body(model.jnt_bodyid[i]).name for i in range(model.njnt)
                           if model.jnt_type[i] == mujoco.mjtJoint.mjJNT_FREE]
            base = list(data.body('base_link').xpos)
        self.assertNotIn('floating_base', names)  # the free joint of the swerve base is gone
        self.assertTrue(free_bodies and all(name.startswith('pick_') for name in free_bodies), free_bodies)  # only items float
        self.client.move_joints({'arm_l_joint2': self.joint('arm_l_joint2') + 0.05})
        with world.lock:
            self.assertEqual(list(data.body('base_link').xpos), base)  # the arm's reaction never moves the base

    def test_every_camera_renders_a_png_of_a_real_picture(self):
        for name in CAMERAS:
            with self.subTest(camera=name):
                status, body = fetch(self.url, '/camera/%s.png' % name)
                self.assertEqual(status, 200)
                self.assertTrue(body.startswith(PNG_SIGNATURE))
                self.assertGreater(len(body), 2000)  # an empty picture would compress to a few hundred bytes

    def test_an_unknown_camera_is_a_404(self):
        self.assertEqual(fetch(self.url, '/camera/nothing.png')[0], 404)

    def test_two_cameras_see_two_different_pictures(self):
        head = fetch(self.url, '/camera/head_cam.png')[1]
        wrist = fetch(self.url, '/camera/wrist_l_cam.png')[1]
        self.assertNotEqual(head, wrist)

    def test_scene_lists_the_cameras_and_the_ground_truth_items_like_the_scene_server(self):
        status, body = fetch(self.url, '/scene')
        self.assertEqual(status, 200)
        scene = json.loads(body)
        self.assertEqual(set(scene), {'scene', 'robot', 'cameras', 'items', 'ros_bridge'})
        self.assertEqual(scene['scene'], 'workbench_pick_place')  # the bench of the BG2 scene: the same declared places
        self.assertEqual(scene['robot'], 'ffw_sg2')
        self.assertTrue(set(CAMERAS) <= set(scene['cameras']))
        self.assertEqual(set(scene['items']), {'pick_cube', 'pick_cylinder', 'pick_block'})
        self.assertEqual(scene['items']['pick_cube']['mass_kg'], 0.08)
        self.assertEqual(len(scene['items']['pick_cube']['pos']), 3)

    @unittest.skipUnless(HAVE_PIL, 'the colour picture of /rgbd and /snapshot.png is encoded with PIL')
    def test_rgbd_gives_colour_depth_and_the_camera_model(self):
        status, body = fetch(self.url, '/rgbd?camera=head_cam')
        self.assertEqual(status, 200)
        shot = json.loads(body)
        self.assertEqual((shot['camera'], shot['width'], shot['height']), ('head_cam', 640, 480))
        self.assertEqual(shot['frame'], 'base_link')
        self.assertTrue(base64.b64decode(shot['rgb']).startswith(b'\xff\xd8'))  # a JPEG
        self.assertEqual(set(shot['intrinsics']), {'fx', 'fy', 'cx', 'cy'})
        self.assertEqual(fetch(self.url, '/rgbd?camera=nothing')[0], 404)

    @unittest.skipUnless(HAVE_PIL, 'the colour picture of /rgbd and /snapshot.png is encoded with PIL')
    def test_snapshot_is_a_png_of_the_named_camera(self):
        status, body = fetch(self.url, '/snapshot.png?camera=wrist_r_cam')
        self.assertEqual(status, 200)
        self.assertTrue(body.startswith(PNG_SIGNATURE))

    def test_health_says_it_serves_the_camera_and_the_scene(self):
        health = self.client.health()
        self.assertNotIn('camera', health['unsupported'])
        self.assertIn('base', health['unsupported'])  # the swerve base is not driven
        self.assertEqual(health['scene'], 'workbench_pick_place')

    def test_the_tool_pose_comes_from_the_urdf_model_and_the_measured_joints(self):
        pose = self.client.tool_pose('left')
        self.assertEqual(len(pose['position']), 3)
        self.assertEqual(pose['frame'], 'base')


if __name__ == '__main__':
    unittest.main()
