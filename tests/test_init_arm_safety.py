"""init_arm moves nothing while a hand holds something, and raises a low lift before the arms swing to ready."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import unittest

from fake_motion_server import FakeMotionTest

from aiworker_robot.skills.init import init_arm

HOLD_RAD = 0.6  # the gripper joint stopped on an object


class InitArmSafety(FakeMotionTest):
    def moved(self):
        return [body['targets'] for body in self.robot.posts('/move_joints')]

    def test_a_hand_that_holds_something_is_a_refusal_before_any_motion(self):
        for side, arm in (('l', 'left'), ('r', 'right')):
            self.robot.joints.update(gripper_l_joint1=0.0, gripper_r_joint1=0.0)
            self.robot.joints['gripper_%s_joint1' % side] = HOLD_RAD
            out = init_arm(None)
            self.assertFalse(out['isdone'], out)
            self.assertIn('%s gripper holds something' % arm, out['msg'])
            self.assertEqual(self.robot.received, [])  # nothing was even asked for

    def test_hands_closed_on_nothing_are_not_holding(self):
        self.robot.joints.update(gripper_l_joint1=1.095, gripper_r_joint1=1.1)
        self.assertTrue(init_arm(None)['isdone'])

    def test_a_low_lift_is_raised_before_the_arms_move(self):
        self.robot.joints['lift_joint'] = -0.5  # where pick leaves it: `ready` arms would go under the bench
        self.assertTrue(init_arm(None)['isdone'])
        self.assertEqual(self.moved()[0], {'lift_joint': 0.0})
        self.assertEqual(len(self.moved()[1]), 14)

    def test_a_lift_that_cannot_be_raised_leaves_the_arms_alone(self):
        self.robot.joints['lift_joint'] = -0.5
        self.robot.fail_with = ('aborted', 'stuck')
        out = init_arm(None)
        self.assertFalse(out['isdone'])
        self.assertIn('raise the lift', out['msg'])
        self.assertEqual(len(self.moved()), 1)


if __name__ == '__main__':
    unittest.main()
