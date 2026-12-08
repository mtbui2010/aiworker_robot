"""Lowering the lift from the ready pose drives the hands into the workbench: robot_body must abort the move.

Real MuJoCo (python of env kcare_mujoco); skips without mujoco, the robot model or robot_body. The rule itself
is robot_body's (docs/contract.md, held joints); this checks it on this robot's scene and numbers.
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

ELBOWS = ('arm_l_joint4', 'arm_r_joint4')  # what the bench pushes when the hands land on it


@unittest.skipUnless(READY, 'needs mujoco, robot_body and sim/scripts/fetch_models.sh to have run')
class LiftContact(unittest.TestCase):
    def setUp(self):
        from robot_body.unified.api import RobotAPI
        from robot_body.unified.declaration import load_declaration

        from aiworker_robot.mujoco_driver import AiworkerMujocoDriver

        declaration = load_declaration(ROOT / 'robot.yaml', 'ffw_bg2', backend='mujoco')  # D1: the BG2 is named, the default is the SG2 now
        self.driver = AiworkerMujocoDriver(declaration, realtime=False)
        self.addCleanup(self.driver.close)
        self.api = RobotAPI(declaration, self.driver)

    def lift(self, height):
        return self.api.command('joints', 'move', {'targets': {'lift_joint': height}})

    def elbows(self):
        return [self.driver.state().joints[name] for name in ELBOWS]

    def test_lowering_into_the_bench_aborts_before_the_arms_give_way_far(self):
        start = self.elbows()
        result = self.lift(-0.4)
        self.assertEqual((result.status, result.code), ('aborted', 'blocked'), result.msg)
        self.assertIn('held joint arm_', result.msg)
        for was, now in zip(start, self.elbows()):
            self.assertLess(abs(now - was), 0.04)  # it was 0.125 rad with nothing watching

    def test_the_lift_can_come_back_up(self):
        self.assertFalse(self.lift(-0.4).ok)
        result = self.lift(-0.1)
        self.assertTrue(result.ok, result.msg)

    def test_small_steps_down_are_stopped_too(self):
        start = self.elbows()
        height, result = -0.15, self.lift(-0.15)
        while result.ok and height > -0.4:
            height -= 0.01
            result = self.lift(height)
        for _ in range(3):  # a caller that insists: the first failure may be the lift stalling short
            height -= 0.01
            result = self.lift(height)
        self.assertIn('held joint arm_', result.msg)
        for was, now in zip(start, self.elbows()):
            self.assertLess(abs(now - was), 0.04)

    def test_twenty_retries_do_not_dig_deeper(self):
        self.assertFalse(self.lift(-0.4).ok)
        elbows, height = self.elbows(), self.driver.state().joints['lift_joint']
        for attempt in range(20):
            if attempt % 2:  # every other retry goes up first
                self.assertTrue(self.lift(-0.1).ok)
            result = self.lift(-0.4)
            self.assertEqual((result.status, result.code), ('aborted', 'blocked'), result.msg)
        for was, now in zip(elbows, self.elbows()):
            self.assertLess(abs(now - was), 0.01)  # one tolerance in all (was 3 mrad per retry)
        self.assertGreater(self.driver.state().joints['lift_joint'], height - 0.003)

    def test_a_reset_forgets_the_push(self):
        self.assertFalse(self.lift(-0.4).ok)
        self.driver.reset()
        result = self.lift(-0.2)  # clear of the bench, a pose a stale place would still judge
        self.assertTrue(result.ok, result.msg)
        self.assertIn('held joint arm_', self.lift(-0.4).msg)

    def test_moving_the_arms_back_opens_the_way(self):
        self.assertFalse(self.lift(-0.4).ok)
        self.assertTrue(self.lift(-0.1).ok)
        self.assertIn('nothing was sent', self.lift(-0.4).msg)
        ready = {name: -1.3 for name in ELBOWS}
        self.assertTrue(self.api.command('joints', 'move', {'targets': ready}).ok)
        result = self.lift(-0.2)
        self.assertTrue(result.ok, result.msg)

    def test_a_lift_move_clear_of_the_bench_succeeds(self):
        for height in (-0.2, 0.0, -0.1):
            result = self.lift(height)
            self.assertTrue(result.ok, result.msg)


if __name__ == '__main__':
    unittest.main()
