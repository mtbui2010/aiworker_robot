"""The driver side of the Sim bar in real MuJoCo: free bodies back at their start, the robot home, the clock kept.

Real MuJoCo (python of env kcare_mujoco or sim); skips without mujoco, the robot model or robot_body.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import sys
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

START = {'pick_cube': (0.68, 0.22, 0.76), 'pick_cylinder': (0.75, 0.08, 0.76), 'pick_block': (0.82, 0.30, 0.77)}  # the MJCF


@unittest.skipUnless(READY, 'needs mujoco, robot_body and sim/scripts/fetch_models.sh to have run')
class SimObjectsTest(unittest.TestCase):
    def setUp(self):
        from robot_body.unified.declaration import load_declaration

        from aiworker_robot.mujoco_driver import AiworkerMujocoDriver

        declaration = load_declaration(ROOT / 'robot.yaml', 'ffw_bg2', backend='mujoco')  # D1: the BG2 is named, the default is the SG2 now
        self.driver = AiworkerMujocoDriver(declaration, realtime=False)
        self.addCleanup(self.driver.close)

    def positions(self):
        return {item['body']: item['pos'] for item in self.driver.object_poses()}

    def throw_objects(self):
        """Put every free body somewhere else with a speed, as a pick that went wrong would."""
        data = self.driver.data
        for body in START:
            joint = self.driver.model.body(body).jntadr[0]
            adr, dof = self.driver.model.jnt_qposadr[joint], self.driver.model.jnt_dofadr[joint]
            data.qpos[adr:adr + 3] = (0.3, -0.4, 1.2)
            data.qvel[dof:dof + 3] = (1.0, 1.0, 1.0)
        mujoco.mj_forward(self.driver.model, data)

    def test_the_free_bodies_are_the_three_items_at_the_poses_of_the_scene_file(self):
        found = self.positions()
        self.assertEqual(sorted(found), sorted(START))
        for body, at in START.items():
            for got, want in zip(found[body], at):
                self.assertAlmostEqual(got, want, places=3, msg=body)

    def test_restore_objects_puts_them_back_with_no_speed(self):
        self.throw_objects()
        self.assertNotAlmostEqual(self.positions()['pick_cube'][0], 0.68, places=2)
        names = self.driver.restore_objects()
        self.assertEqual(sorted(names), sorted(START))
        for body, at in START.items():
            for got, want in zip(self.positions()[body], at):
                self.assertAlmostEqual(got, want, places=4, msg=body)
        model = self.driver.model
        for body in START:  # 6 dofs of each free body
            dof = model.jnt_dofadr[model.body(body).jntadr[0]]
            self.assertEqual(float(abs(self.driver.data.qvel[dof:dof + 6]).max()), 0.0, body)

    def test_restore_objects_leaves_the_robot_where_it_is(self):
        self.driver.write_joints({'lift_joint': -0.2})
        before = self.driver.state().joints['lift_joint']
        self.driver.restore_objects()
        self.assertEqual(self.driver.state().joints['lift_joint'], before)

    def test_restore_all_takes_the_robot_home_opens_the_hands_and_keeps_the_clock(self):
        self.driver.write_joints({'lift_joint': -0.2})
        self.driver.write_gripper('left', 0.0)
        self.throw_objects()
        self.driver.step(0.2)
        clock = self.driver.now()
        self.driver.restore_all()
        self.assertAlmostEqual(self.driver.state().joints['lift_joint'], self.driver.ready_pose['lift_joint'], places=3)
        self.assertGreater(self.driver.state().gripper['left'].width, 0.0)
        self.assertEqual(self.driver.now(), clock)  # the sim clock never goes back
        self.assertAlmostEqual(self.positions()['pick_cube'][0], 0.68, places=4)

    def test_robot_pose_is_where_the_model_puts_the_base(self):
        pose = self.driver.robot_pose()
        self.assertEqual(len(pose['pos']), 3)
        self.assertAlmostEqual(pose['yaw_deg'], 0.0, places=1)  # docs/scenes.md: the robot faces +x at the origin


if __name__ == '__main__':
    unittest.main()
