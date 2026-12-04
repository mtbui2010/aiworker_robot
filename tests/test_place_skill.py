"""place against a fake robot: the call order, the release height and every failure path."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import unittest

from fake_arm import CLOSED_RAD, HOLD_RAD, FakeArm

from aiworker_robot.skills import pick as pick_module
from aiworker_robot.skills.pick import pick, place

ITEMS = {'pick_cube': [0.68, 0.22, 0.74], 'pick_cylinder': [0.75, 0.08, 0.76], 'pick_block': [0.82, 0.30, 0.77]}


class PlaceCase(unittest.TestCase):
    def setUp(self):
        self.robot = FakeArm(ITEMS).install(self)
        self.robot.gripper['left'] = HOLD_RAD  # the left arm holds something

    def poses(self):
        return [c[2] for c in self.robot.motions if c[0] == 'movel']

    def refused(self, out, text):
        self.assertFalse(out['isdone'], out)
        self.assertIn(text, out['msg'])

    def opened(self):
        return ('grip', 'left', 'open') in self.robot.calls


class PlaceSuccessTest(PlaceCase):
    def test_calls_the_primitives_in_order_keeping_the_tool_orientation(self):
        out = place(inputs='0.7,0.1,0.8')
        self.assertTrue(out['isdone'], out)
        # x + 0.012*sin45 (pads behind a tilted tool point); z + 0.035 offset (unknown object) + 0.01 clearance
        above = (0.7085, 0.1, 0.945, 180.0, -45.0, 0.0)
        down = (0.7085, 0.1, 0.845, 180.0, -45.0, 0.0)
        self.assertEqual(self.robot.calls, [
            ('joints',), ('joints',),                          # which arm holds (both are read)
            ('arm_pose', 'left'),                              # keep the orientation of the grasp
            ('movel', 'left', above), ('movel', 'left', down),
            ('joints',),                                       # still holding before letting go
            ('grip', 'left', 'open'), ('movel', 'left', above),
            ('joints',)])                                      # empty
        self.assertEqual((out['arm'], out['target']), ('left', [0.7, 0.1, 0.8]))

    def test_coordinates_mean_where_the_centre_of_the_object_goes(self):
        place(inputs='cube>>0.7,0.1,0.8')  # the cube is grasped at its centre: offset 0, clearance 0.01
        self.assertEqual(self.poses()[1][:3], (0.7085, 0.1, 0.81))

    def test_a_straight_down_hold_needs_no_forward_shift(self):
        self.robot.orientation = [180.0, 0.0, 0.0]
        place(inputs='cube>>0.7,0.1,0.8')
        self.assertEqual(self.poses()[1][:3], (0.7, 0.1, 0.81))

    def test_the_forward_shift_follows_the_heading_of_the_gripper(self):
        self.robot.orientation = [180.0, -45.0, 90.0]  # tilted toward +y
        place(inputs='cube>>0.7,0.1,0.8')
        self.assertEqual(self.poses()[1][:3], (0.7, 0.1085, 0.81))

    def test_on_another_object_releases_above_its_top(self):
        out = place(inputs='cube>>cylinder')
        self.assertTrue(out['isdone'], out)
        # cylinder top 0.76 + 0.04, plus half the cube 0.02, plus clearance 0.01
        self.assertEqual(self.poses()[1][:3], (0.7585, 0.08, 0.83))

    def test_remembers_what_pick_took(self):
        self.robot.gripper['left'] = 0.0
        self.assertTrue(pick(inputs='block')['isdone'])
        self.robot.calls.clear()
        out = place(inputs='cylinder')
        self.assertTrue(out['isdone'], out)
        # cylinder top 0.80 + block half 0.05 + grasp offset 0.035 + 0.01
        self.assertEqual(self.poses()[1][:3], (0.7585, 0.08, 0.895))
        self.assertEqual(pick_module._held, {})  # forgotten once it is put down

    def test_unknown_held_object_is_released_from_the_safe_side(self):
        place(inputs='cylinder')  # largest graspable: half height 0.05, offset 0.035
        self.assertEqual(self.poses()[1][:3], (0.7585, 0.08, 0.895))

    def test_with_both_hands_full_the_named_object_picks_the_arm(self):
        self.robot.gripper['right'] = HOLD_RAD
        pick_module._held.update({'left': 'pick_block', 'right': 'pick_cube'})
        self.assertEqual(place(inputs='cube>>0.7,-0.2,0.8')['arm'], 'right')


class PlaceFailureTest(PlaceCase):
    def test_nothing_held_moves_nothing(self):
        self.robot.gripper['left'] = CLOSED_RAD
        self.refused(place(inputs='cylinder'), 'nothing in the gripper')
        self.assertEqual(self.robot.motions, [])

    def test_the_named_arm_must_be_the_one_holding(self):
        self.refused(place(inputs='cylinder', arm='right'), 'nothing in the gripper')
        self.assertEqual(self.robot.motions, [])

    def test_two_full_hands_and_no_hint_asks_for_the_arm(self):
        self.robot.gripper['right'] = HOLD_RAD
        self.refused(place(inputs='0.7,0.1,0.8'), 'arm=')
        self.assertEqual(self.robot.motions, [])
        self.assertTrue(place(inputs='0.7,-0.2,0.8', arm='right')['isdone'])

    def test_absent_target_moves_nothing(self):
        self.refused(place(inputs='cube>>shelf'), 'not found')
        self.assertEqual(self.robot.motions, [])

    def test_bad_arguments_are_refused_before_any_motion(self):
        for params in ({'inputs': None}, {'inputs': 'cube>>'}, {'inputs': '0.7,0.1'}, {'inputs': '0.7,0.1,high'},
                       {'inputs': '0.7,0.1,inf'}, {'inputs': 'cylinder', 'arm': 'middle'},
                       {'inputs': 'cylinder', 'approach': 'x'}, {'inputs': 'cube>>cube'},
                       {'inputs': 'spoon>>cylinder'}):
            self.assertFalse(place(**params)['isdone'], params)
        self.assertEqual(self.robot.motions, [])

    def test_unreachable_target_keeps_the_object(self):
        self.robot.fail = lambda c: 'IK: unreachable' if c[0] == 'movel' else None
        out = place(inputs='cylinder')
        self.refused(out, 'cannot reach')
        self.assertIn('holding', out['msg'])
        self.assertFalse(self.opened())
        self.assertEqual(len(self.robot.motions), 1)

    def test_blocked_way_down_goes_back_up_and_keeps_the_object(self):
        self.robot.fail = lambda c: 'blocked' if c[0] == 'movel' and c[2][2] == 0.81 else None
        self.refused(place(inputs='cube>>0.7,0.1,0.8'), 'blocked')
        self.assertFalse(self.opened())
        self.assertEqual([p[2] for p in self.poses()], [0.91, 0.81, 0.91])

    def test_object_lost_on_the_way_is_reported_and_the_hand_stays_shut(self):
        def slip(call):
            if call[0] == 'movel':
                self.robot.gripper['left'] = CLOSED_RAD
        self.robot.on_call = slip
        self.refused(place(inputs='cylinder'), 'lost the object')
        self.assertFalse(self.opened())

    def test_failed_release_is_a_failure(self):
        self.robot.fail = lambda c: 'gripper fault' if c[0] == 'grip' else None
        self.refused(place(inputs='cylinder'), 'gripper fault')
        self.assertEqual(self.robot.motions[-1], ('grip', 'left', 'open'))

    def test_failed_retreat_is_a_failure_that_says_it_was_released(self):
        self.robot.fail = lambda c: 'blocked' if c[0] == 'movel' and self.opened() else None
        out = place(inputs='cylinder')
        self.refused(out, 'blocked')
        self.assertIn('released', out['msg'])

    def test_object_still_in_the_gripper_afterwards_is_a_failure(self):
        def stick(call):
            if call[0] == 'movel' and self.opened():
                self.robot.gripper['left'] = HOLD_RAD  # the fingers did not let go
        self.robot.on_call = stick
        self.refused(place(inputs='cylinder'), 'still in the gripper')

    def test_a_primitive_that_raises_becomes_a_failure_result(self):
        def explode(call):
            raise ConnectionError('gone')
        self.robot.on_call = explode
        self.refused(place(inputs='cylinder'), 'ConnectionError: gone')


if __name__ == '__main__':
    unittest.main()
