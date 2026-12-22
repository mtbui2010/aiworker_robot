"""pick and grasp_succeed against a fake robot: the call order, the grasp geometry and every failure path."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import math
import sys
import types
import unittest
from unittest import mock

from fake_arm import CLOSED_RAD, HOLD_RAD, OPEN_RAD, FakeArm

from aiworker_robot.skills import pick as pick_module
from aiworker_robot.skills.pick import grasp_succeed, pick

CUBE = [0.68, 0.22, 0.74]    # left side (y > 0), half height 0.02
BLOCK = [0.82, -0.30, 0.77]  # right side, half height 0.05: taller than the finger depth


def top_down(x, y, z, pitch=0.0):
    """The pose tuple the fake records: gripper down, tilted forward by `pitch` degrees.

    A tilted gripper goes 0.012*sin(pitch) further forward, so its finger pads (behind the tool point) meet the object.
    """
    return (round(x + 0.012 * math.sin(math.radians(pitch)), 4), y, z, 180.0, 0.0 - pitch, 0.0)


class PickCase(unittest.TestCase):
    def setUp(self):
        self.robot = FakeArm({'pick_cube': CUBE, 'pick_block': BLOCK, 'pick_load': [0.78, 0.15, 0.86]}).install(self)

    def tilts(self):
        """The pitch of every move above the object, in order."""
        return [-c[2][4] for c in self.robot.motions if c[0] == 'movel' and c[2][2] == 0.84]


class PickSuccessTest(PickCase):
    def test_calls_the_primitives_in_order(self):
        out = pick(inputs='cube')
        self.assertTrue(out['isdone'], out)
        above, at = top_down(0.68, 0.22, 0.84), top_down(0.68, 0.22, 0.74)
        self.assertEqual(self.robot.calls, [
            ('find',), ('joints',),                          # where is it; the hand must be empty
            ('movej', 'left', 'ready'), ('grip', 'left', 'open'),
            ('movel', 'left', above), ('movel', 'left', at), ('grip', 'left', 'close'),
            ('movel', 'left', above), ('joints',)])          # lift, then check the grasp
        self.assertEqual((out['arm'], out['object'], out['pitch_deg']), ('left', 'pick_cube', 0.0))
        self.assertEqual(out['gripper_rad'], HOLD_RAD)

    def test_auto_arm_takes_the_side_of_the_object(self):
        self.assertEqual(pick(inputs='block')['arm'], 'right')

    def test_a_named_arm_wins_over_the_side(self):
        self.assertEqual(pick(inputs='cube', arm='right')['arm'], 'right')
        self.assertEqual({c[1] for c in self.robot.motions}, {'right'})

    def test_tall_object_is_grasped_below_its_top_not_at_its_origin(self):
        pick(inputs='block')  # top is 0.05 above the origin; the block declares a grip 0.015 below it
        heights = [c[2][2] for c in self.robot.motions if c[0] == 'movel']
        self.assertEqual(heights, [0.905, 0.805, 0.905])

    def test_a_tilted_gripper_reaches_further_so_the_pads_meet_the_object(self):
        pick(inputs='cube', pitch='30')
        self.assertEqual({c[2][0] for c in self.robot.motions if c[0] == 'movel'}, {0.686})  # 0.68 + 0.012 * 0.5

    def test_distances_arrive_as_strings_from_the_command_line(self):
        out = pick(inputs='cube', approach='0.2', lift_height='0.05', pitch='45')
        self.assertTrue(out['isdone'], out)
        poses = [c[2] for c in self.robot.motions if c[0] == 'movel']
        self.assertEqual(poses, [top_down(0.68, 0.22, 0.94, 45), top_down(0.68, 0.22, 0.74, 45),
                                 top_down(0.68, 0.22, 0.79, 45)])

    def test_tilts_forward_when_top_down_cannot_reach_and_keeps_the_tilt(self):
        self.robot.fail = lambda c: 'IK: unreachable' if c[0] == 'movel' and c[2][4] > -45 else None
        out = pick(inputs='cube')
        self.assertTrue(out['isdone'], out)
        self.assertEqual(out['pitch_deg'], 45.0)
        self.assertEqual(self.tilts(), [0.0, 30.0, 45.0, 45.0])  # two refused, then above and lift

    def test_next_tilt_when_only_the_way_down_fails(self):
        self.robot.fail = lambda c: 'joint jump' if c[0] == 'movel' and c[2][2] == 0.74 and c[2][4] == 0 else None
        out = pick(inputs='cube')
        self.assertTrue(out['isdone'], out)
        self.assertEqual(out['pitch_deg'], 30.0)

    def test_close_that_stalls_on_the_object_still_counts_as_a_grasp(self):
        self.robot.fail = lambda c: 'target not reached' if c == ('grip', 'left', 'close') else None
        self.assertTrue(pick(inputs='cube')['isdone'])


class PickFailureTest(PickCase):
    def refused(self, out, text):
        self.assertFalse(out['isdone'], out)
        self.assertIn(text, out['msg'])

    def test_absent_object_moves_nothing(self):
        self.refused(pick(inputs='banana'), 'not found')
        self.assertEqual(self.robot.motions, [])

    def test_object_wider_than_the_gripper_moves_nothing(self):
        self.refused(pick(inputs='load'), 'wider than the gripper')
        self.assertEqual(self.robot.motions, [])

    def test_object_without_grasp_data_is_not_guessed(self):
        self.robot.items['pick_new_thing'] = [0.6, 0.1, 0.8]
        self.refused(pick(inputs='new_thing'), 'no grasp data')
        self.assertEqual(self.robot.motions, [])

    def test_an_arm_that_already_holds_something_is_not_opened(self):
        self.robot.gripper['left'] = HOLD_RAD
        self.refused(pick(inputs='cube'), 'occupied')
        self.assertEqual(self.robot.motions, [])

    def test_unreachable_at_every_tilt_returns_to_ready_without_closing(self):
        self.robot.fail = lambda c: 'IK: unreachable' if c[0] == 'movel' else None
        out = pick(inputs='cube')
        self.refused(out, 'cannot reach')
        self.assertIn('IK: unreachable', out['msg'])
        self.assertEqual(self.tilts(), [0.0, 30.0, 45.0, 60.0, 75.0])
        self.assertEqual(self.robot.motions[-1], ('movej', 'left', 'ready'))
        self.assertNotIn(('grip', 'left', 'close'), self.robot.motions)

    def test_nothing_grasped_opens_the_hand_and_returns_to_ready(self):
        self.robot.close_stops_at = CLOSED_RAD
        self.refused(pick(inputs='cube'), 'could not grasp')
        self.assertEqual(self.robot.motions[-2:], [('grip', 'left', 'open'), ('movej', 'left', 'ready')])
        self.assertEqual(pick_module._held, {})

    def test_close_that_fails_with_an_empty_hand_stops_there(self):
        self.robot.close_stops_at = CLOSED_RAD
        self.robot.fail = lambda c: 'motor fault' if c == ('grip', 'left', 'close') else None
        self.refused(pick(inputs='cube'), 'motor fault')
        self.assertEqual(self.robot.motions[-1], ('grip', 'left', 'close'))

    def test_failed_move_to_ready_stops_before_anything_else(self):
        self.robot.fail = lambda c: 'motion server down' if c[0] == 'movej' else None
        self.refused(pick(inputs='cube'), 'motion server down')
        self.assertEqual(self.robot.motions, [('movej', 'left', 'ready')])

    def test_failed_gripper_open_stops_before_approaching(self):
        self.robot.fail = lambda c: 'gripper fault' if c[0] == 'grip' else None
        self.refused(pick(inputs='cube'), 'gripper fault')
        self.assertEqual(self.robot.motions[-1], ('grip', 'left', 'open'))

    def test_failed_lift_says_the_object_is_still_held(self):
        self.robot.fail = (lambda c: 'blocked' if c[0] == 'movel' and ('grip', 'left', 'close') in self.robot.calls
                           else None)
        out = pick(inputs='cube')
        self.refused(out, 'blocked')
        self.assertIn('holding', out['msg'])
        self.assertEqual(pick_module._held, {'left': 'pick_cube'})  # so a later place knows what it has

    def test_bad_arguments_are_refused_before_any_motion(self):
        for params in ({'arm': 'middle'}, {'approach': 'high'}, {'approach': '-1'}, {'lift_height': 'nan'},
                       {'pitch': 'sideways'}, {'pitch': '120'}):
            out = pick(inputs='cube', **params)
            self.assertFalse(out['isdone'], params)
        self.assertEqual(self.robot.motions, [])
        self.assertFalse(pick()['isdone'])  # no object named

    def test_a_primitive_that_raises_becomes_a_failure_result(self):
        def explode(call):
            raise RuntimeError('socket closed')
        self.robot.on_call = explode
        self.refused(pick(inputs='cube'), 'RuntimeError: socket closed')


class GraspSucceedTest(PickCase):
    def holding(self, reading):
        self.robot.gripper['left'] = reading
        return grasp_succeed(arm='left')['isdone']

    def test_stopped_short_of_closed_is_holding(self):
        self.assertTrue(self.holding(HOLD_RAD))

    def test_fully_closed_is_empty(self):
        self.assertFalse(self.holding(CLOSED_RAD))
        self.assertFalse(self.holding(CLOSED_RAD - 0.02))  # inside the margin

    def test_an_open_hand_holds_nothing(self):
        self.assertFalse(self.holding(OPEN_RAD))

    def test_accepts_the_wrapped_joint_state_of_the_http_route(self):
        wrapped = types.SimpleNamespace(joint_state=lambda: {'joints': {'gripper_r_joint1': HOLD_RAD}})
        with mock.patch.object(pick_module, '_primitives', lambda: wrapped):
            self.assertTrue(grasp_succeed(arm='right')['isdone'])

    def test_missing_joint_or_bad_arm_is_a_failure_not_a_crash(self):
        empty = types.SimpleNamespace(joint_state=lambda: {})
        with mock.patch.object(pick_module, '_primitives', lambda: empty):
            self.assertIn('KeyError', grasp_succeed(arm='left')['msg'])
        self.assertFalse(grasp_succeed(arm='auto')['isdone'])


class PrimitivesTest(unittest.TestCase):
    def test_primitives_come_from_the_motion_skills(self):
        names = {'arm': ('arm_pose', 'movej', 'movel'), 'grip': ('grip',)}
        fakes = {}
        for module, functions in names.items():
            fakes['aiworker_robot.skills.' + module] = types.SimpleNamespace(**{f: object() for f in functions})
        client = types.SimpleNamespace(joint_state=object())
        fakes['aiworker_robot.skills._motion_client'] = types.SimpleNamespace(motion=lambda node=None: client)
        with mock.patch.dict(sys.modules, fakes):
            got = pick_module._primitives()
        arm, grip = fakes['aiworker_robot.skills.arm'], fakes['aiworker_robot.skills.grip']
        self.assertEqual((got.arm_pose, got.movej, got.movel, got.grip, got.joint_state),
                         (arm.arm_pose, arm.movej, arm.movel, grip.grip, client.joint_state))


if __name__ == '__main__':
    unittest.main()
