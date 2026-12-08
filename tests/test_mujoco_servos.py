"""Every servo of the SG2 in MuJoCo can follow a goal to the link's tolerance (found by the button table, job B1).

The SG2 lift has a dry friction of 100 N and a position gain of 10000 N/m: the servo stops up to 0.01 m before its target, more
than the 0.003 m a goal is judged by, so every lift step of 0.02 m aborted ("stopped short of the target"). The link lowers the
friction of a joint whose dead band (friction loss / gain) is wider than a fraction of the tolerance; the gains stay the model's.
Needs the sim python (mujoco) and the robot model; skips without them.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault('MUJOCO_GL', 'egl')  # headless rendering; set before mujoco is imported
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'sim' / 'scripts'))  # scene_loader

from aiworker_robot.real.link import TrajectoryPoint
from aiworker_robot.real.profile import load_real_profile

try:
    import mujoco  # noqa: F401
    import scene_loader
    READY = scene_loader.models_available()
except ImportError:  # the system python has no mujoco
    READY = False

if READY:
    from aiworker_robot.real import mujoco_link


@unittest.skipUnless(READY, 'needs mujoco and sim/scripts/fetch_models.sh to have run')
class ServoDeadBand(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profile = load_real_profile('ffw_sg2')
        cls.link = mujoco_link.MujocoLink(cls.profile)
        cls.addClassCleanup(cls.link.world.close)

    def band(self, joint):
        """The dead band of a joint's servo: the position error that its dry friction hides, in rad or m."""
        model = self.link.world.model
        _, servo, dof = self.link._indices[joint]
        return model.dof_frictionloss[dof] / model.actuator_gainprm[servo][0]

    def tolerance(self, joint):
        return mujoco_link.TOLERANCE_M if self.profile.joints[joint].kind == 'prismatic' else mujoco_link.TOLERANCE_RAD

    def test_no_servo_hides_more_error_than_a_third_of_the_tolerance_of_a_goal(self):
        for joint in self.profile.joint_names():
            with self.subTest(joint=joint):
                self.assertLessEqual(self.band(joint), self.tolerance(joint) / 3.0)

    def test_the_servo_gains_stay_the_models_own_so_an_obstacle_is_pushed_with_the_same_force(self):
        model = self.link.world.model
        for joint, gain in (('lift_joint', 10000.0), ('arm_l_joint1', 600.0), ('head_joint1', 200.0)):
            _, servo, _ = self.link._indices[joint]
            self.assertEqual((model.actuator_gainprm[servo][0], model.actuator_biasprm[servo][1]), (gain, -gain), joint)

    def test_a_lift_step_of_two_centimetres_ends_succeeded_within_the_tolerance(self):
        self.link.open()
        self.addCleanup(self.link.close)
        goal = self.link.send_trajectory('lift_controller', ['lift_joint'], [TrajectoryPoint({'lift_joint': -0.02}, 1.0)])
        outcome = goal.wait(10.0)
        self.assertEqual((outcome.status, outcome.message), ('succeeded', ''))
        self.assertAlmostEqual(self.link.sample().positions['lift_joint'], -0.02, delta=mujoco_link.TOLERANCE_M)


if __name__ == '__main__':
    unittest.main()
