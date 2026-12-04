"""pick on a robot with a lift: it works from a declared stance (hands clear of the table), never from `ready`."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import unittest

from fake_arm import CLOSED_RAD, HOLD_RAD, FakeArm

from aiworker_robot.skills import _grasp, _robot_data, _stance
from aiworker_robot.skills.pick import pick

CUBE = [0.68, 0.22, 0.74]
STANCE = _grasp.facts()['stance']


class LiftArm(FakeArm):
    """A FakeArm that also reports a lift and arm joints, and obeys lift moves."""

    def __init__(self, items=None, lift=-0.3):
        super().__init__(items)
        self.lift_height = lift
        self.arms = {name: 0.0 for name in _robot_data.pose(STANCE['pose']) if name.startswith('arm_')}

    def joint_state(self):
        return dict(super().joint_state(), lift_joint=self.lift_height, **self.arms)

    def lift(self, node=None, inputs=None, **params):
        result = self._run(('lift', inputs))
        if result['isdone']:
            self.lift_height = inputs
        return result

    def primitives(self):
        out = super().primitives()
        out.lift = self.lift
        return out

    @property
    def motions(self):
        return [c for c in self.calls if c[0] in ('lift', 'movej', 'movel', 'grip')]

    def stand_ready(self):
        """Put the arms and the lift where the stance wants them."""
        pose = _robot_data.pose(STANCE['pose'])
        self.arms = {name: pose[name] for name in self.arms}
        self.lift_height = STANCE['lift_pick_m']


class StanceCase(unittest.TestCase):
    def setUp(self):
        self.robot = LiftArm({'pick_cube': CUBE}).install(self)

    def before_the_grip(self):
        motions = self.robot.motions
        return motions[:motions.index(('grip', 'left', 'open'))]

    def test_raises_the_lift_before_the_arms_move_and_lowers_it_after(self):
        out = pick(inputs='cube')
        self.assertTrue(out['isdone'], out)
        self.assertEqual(self.before_the_grip(), [
            ('lift', 0.0), ('movej', 'left', 'pick_ready'), ('movej', 'right', 'pick_ready'), ('lift', -0.5)])

    def test_never_moves_to_ready_when_it_has_a_stance(self):
        self.robot.fail = lambda c: 'IK: unreachable' if c[0] == 'movel' else None
        self.assertFalse(pick(inputs='cube')['isdone'])
        self.assertEqual({c[2] for c in self.robot.motions if c[0] == 'movej'}, {'pick_ready'})
        self.assertEqual(self.robot.motions[-1], ('movej', 'left', 'pick_ready'))

    def test_a_missed_grasp_goes_back_to_the_stance_pose(self):
        self.robot.close_stops_at = CLOSED_RAD
        self.assertFalse(pick(inputs='cube')['isdone'])
        self.assertEqual(self.robot.motions[-1], ('movej', 'left', 'pick_ready'))

    def test_already_standing_there_moves_nothing_extra(self):
        self.robot.stand_ready()
        self.assertTrue(pick(inputs='cube')['isdone'])
        self.assertEqual(self.before_the_grip(), [])

    def test_a_full_other_hand_is_left_where_it_is(self):
        self.robot.gripper['right'] = HOLD_RAD
        self.assertTrue(pick(inputs='cube')['isdone'])
        self.assertNotIn(('movej', 'right', 'pick_ready'), self.robot.motions)

    def test_a_lift_that_fails_stops_before_the_arms_move(self):
        self.robot.fail = lambda c: 'lift stuck' if c[0] == 'lift' else None
        out = pick(inputs='cube')
        self.assertFalse(out['isdone'])
        self.assertIn('lift stuck', out['msg'])
        self.assertEqual(self.robot.motions, [('lift', 0.0)])

    def test_the_arms_stay_when_the_object_cannot_be_grasped_at_all(self):
        self.robot.items = {'pick_load': [0.78, 0.15, 0.86]}
        self.assertFalse(pick(inputs='load')['isdone'])
        self.assertEqual(self.robot.motions, [])


class PlanTest(unittest.TestCase):
    pose = {'arm_l_joint1': 1.0, 'arm_r_joint1': -1.0}

    def plan(self, lift, left, right, full=()):
        state = {'lift_joint': lift, 'arm_l_joint1': left, 'arm_r_joint1': right}
        return _stance.plan(state, self.pose, STANCE, full)

    def test_no_lift_in_the_joint_state_means_no_stance(self):
        self.assertIsNone(_stance.plan({'gripper_l_joint1': 0.0}, self.pose, STANCE, ()))

    def test_a_raised_lift_is_not_raised_again(self):
        self.assertEqual(self.plan(0.0, 0.0, -1.0), [('movej', 'left'), ('lift', -0.5)])

    def test_standing_there_is_an_empty_plan(self):
        self.assertEqual(self.plan(-0.499, 1.01, -1.0), [])

    def test_a_full_hand_does_not_force_a_move_when_the_rest_is_in_place(self):
        self.assertEqual(self.plan(-0.5, 1.0, 0.3, full=('right',)), [])


if __name__ == '__main__':
    unittest.main()
