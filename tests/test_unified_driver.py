"""The AI Worker's MuJoCo driver and API: same scene and start pose as before, what the core alone does not know.

Real MuJoCo (python of env kcare_mujoco); skips without mujoco, the robot model or robot_body. Physics is
stepped by the test (realtime=False), so no render and no wall clock is involved.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import sys
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helper next to the tests, also under -m unittest
from body_needed import body_folder  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'sim' / 'scripts'))
os.environ.setdefault('MUJOCO_GL', 'egl')

try:
    import mujoco  # noqa: F401
    import scene_loader
    READY = scene_loader.models_available() and body_folder() is not None
except ImportError:  # system python has no mujoco: the tests skip
    READY = False


def declaration():
    from robot_body.unified.declaration import load_declaration
    return load_declaration(ROOT / 'robot.yaml', 'ffw_bg2', backend='mujoco')  # D1: the BG2 is named, the default is the SG2 now


def make_driver(**options):
    from aiworker_robot.mujoco_driver import AiworkerMujocoDriver
    options.setdefault('realtime', False)
    return AiworkerMujocoDriver(declaration(), **options)


@unittest.skipUnless(READY, 'needs mujoco, robot_body and sim/scripts/fetch_models.sh to have run')
class Driver(unittest.TestCase):
    def setUp(self):
        self.driver = make_driver()
        self.addCleanup(self.driver.close)

    def test_it_starts_in_the_ready_pose_with_gravity_compensated(self):
        self.driver.step(2.0)
        joints = self.driver.state().joints
        for name, value in scene_loader.READY_POSE.items():
            # the sim lift has 100 N of friction against kp 10000: it holds anywhere within 10 mm
            self.assertAlmostEqual(joints[name], value, delta=0.01, msg=name)
        commands = self.driver.commands()
        self.assertEqual({n: commands[n] for n in scene_loader.READY_POSE}, scene_loader.READY_POSE)
        self.assertEqual(float(self.driver.model.body_gravcomp.sum()), 25.0)  # as load_scene(gravity_compensation=True)

    def test_the_scene_has_the_robot_cameras_and_the_graspable_items(self):
        self.assertEqual(sorted(self.driver.camera_names()), ['head_cam', 'overview', 'wrist_l_cam', 'wrist_r_cam'])
        self.assertIn('pick_cube', self.driver.items())
        self.assertAlmostEqual(self.driver.items()['pick_cube']['mass_kg'], 0.08, places=3)

    def test_the_manifest_covers_the_added_cameras_and_hashes_the_code_that_adds_them(self):
        manifest = self.driver.manifest()
        self.assertIn('head_cam', [camera['name'] for camera in manifest['cameras']])
        self.assertIn('scripts/scene_loader.py', manifest['sources'])
        self.assertTrue(any(name.endswith('ffw_bg2.xml') for name in manifest['sources']))
        self.assertEqual(len(manifest['hash']), 64)

    def test_the_lift_is_what_holds_still_under_an_arm_line(self):
        self.assertEqual(self.driver.holding_joints('left'), ('lift_joint',))

    def test_an_unknown_scene_is_named(self):
        from robot_body.unified.driver import DriverError
        with self.assertRaises(DriverError) as raised:
            make_driver(scene='no_such_scene')
        self.assertIn('no_such_scene', str(raised.exception))

    def test_without_motion_only_the_cameras_are_served(self):
        driver = make_driver(motion=False)
        self.addCleanup(driver.close)
        self.assertEqual(list(driver.describe().capabilities), ['camera'])

    def test_a_physics_that_stops_stepping_is_a_lost_connection(self):
        from robot_body.unified.driver import ConnectionLost
        driver = make_driver(stall_s=0.05)
        self.addCleanup(driver.close)
        driver.realtime = True  # no thread steps this one: as a hung physics thread
        driver.state()
        time.sleep(0.1)
        self.assertRaises(ConnectionLost, driver.state)


@unittest.skipUnless(READY, 'needs mujoco, robot_body and sim/scripts/fetch_models.sh to have run')
class Api(unittest.TestCase):
    def setUp(self):
        from aiworker_robot.service import AiworkerAPI
        self.driver = make_driver(realtime=True)
        self.api = AiworkerAPI(declaration(), self.driver)
        self.addCleanup(self.api.close)
        # lift to the top: the lines of these tests start there, with room under the hand
        self.assertTrue(self.api.command('joints', 'move', {'targets': {'lift_joint': 0.0}}).ok)

    def _background(self, *command):
        box = {}
        thread = threading.Thread(target=lambda: box.update(result=self.api.command(*command)), daemon=True)
        thread.start()
        deadline = time.time() + 5
        while not self.api.busy_parts() and time.time() < deadline:
            time.sleep(0.005)
        return thread, box

    def line(self, arm='left', up=0.1):
        pose = self.driver.tool_pose(arm, self.driver.state().joints)
        target = [pose.position[0], pose.position[1], pose.position[2] + up]
        return ('joints', 'move_linear', {'arm': arm, 'position': target, 'quaternion': list(pose.quaternion),
                                          'speed_scale': 0.3})

    def test_the_lift_cannot_move_under_a_running_straight_line(self):
        thread, box = self._background(*self.line())
        lift = self.api.command('joints', 'move', {'targets': {'lift_joint': -0.25}})
        other_arm = self.api.command('joints', 'move', {'targets': {'arm_r_joint1': 0.05}})
        thread.join(timeout=60)
        self.assertEqual((lift.status, lift.code), ('busy', 'busy'), lift)
        self.assertTrue(other_arm.ok, other_arm)
        self.assertTrue(box['result'].ok, box)
        self.assertTrue(self.api.command('joints', 'move', {'targets': {'lift_joint': -0.02}}).ok)  # free again

    def test_a_straight_line_cannot_start_under_a_running_lift_move(self):
        thread, box = self._background('joints', 'move', {'targets': {'lift_joint': -0.4}})
        result = self.api.command(*self.line())
        thread.join(timeout=60)
        self.assertEqual(result.status, 'busy', result)
        # the lift move ran (whether the frictional sim lift ends within 3 mm is not the subject here)
        self.assertIn(box['result'].status, ('succeeded', 'aborted'), box)

    def test_a_resting_gripper_reports_its_commanded_width(self):
        self.assertTrue(self.api.command('gripper', 'move', {'name': 'left', 'width': 0.05}).ok)
        gripper = self.api.state()['gripper']['left']
        self.assertAlmostEqual(gripper['commanded_width'], 0.05, places=3)
        self.assertAlmostEqual(gripper['width'], 0.05, delta=0.002)

    def test_stop_keeps_the_force_of_a_gripper_that_squeezes_something(self):
        from robot_body.unified.fake import Fault
        self.driver.inject(Fault.BLOCKED, 'left', 0.05)  # something in the way after 0.05 m
        self.assertTrue(self.api.command('gripper', 'move', {'name': 'left', 'open': False}).ok)
        self.driver.stop()
        time.sleep(0.3)  # the physics runs on after the stop
        gripper = self.api.state()['gripper']['left']
        self.assertAlmostEqual(gripper['commanded_width'], 0.0, delta=0.001)  # still told to close
        self.assertGreater(gripper['width'], 0.01)


if __name__ == '__main__':
    unittest.main()
