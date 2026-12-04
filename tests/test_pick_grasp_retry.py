"""pick squeezes again while the fingers are still moving, and tries again (a new look) after a missed grasp."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import unittest
from unittest import mock

from fake_arm import CLOSED_RAD, OPEN_RAD, FakeArm

from aiworker_robot.skills import _grasp
from aiworker_robot.skills import pick as pick_module
from aiworker_robot.skills.pick import pick

CUBE = [0.68, 0.22, 0.74]
ABOVE_Z = 0.84


class CreepingArm(FakeArm):
    """The first `creeping` closes end as the real service ends them while the fingers still move: aborted, code
    blocked, and nothing held (the stop leaves them where they are)."""

    creeping = 0

    def grip(self, node=None, arm='left', inputs=None, **params):
        result = super().grip(node, arm, inputs, **params)
        if inputs == 'close' and self.creeping:
            self.creeping -= 1
            self.gripper[arm] = OPEN_RAD  # holds() sees nothing yet
            return {'isdone': False, 'code': 'blocked', 'msg': 'grip left failed (aborted): not at the target'}
        return result


class RetryCase(unittest.TestCase):
    def setUp(self):
        self.robot = CreepingArm({'pick_cube': CUBE}).install(self)
        patcher = mock.patch.object(pick_module.time, 'sleep')
        patcher.start()
        self.addCleanup(patcher.stop)

    def closes(self):
        return self.robot.calls.count(('grip', 'left', 'close'))

    def looks(self):
        return self.robot.calls.count(('find',))


class SqueezeAgainTest(RetryCase):
    def test_a_close_that_is_still_moving_is_commanded_again_before_the_lift(self):
        self.robot.creeping = 1
        out = pick(inputs='cube')
        self.assertTrue(out['isdone'], out)
        self.assertEqual((self.closes(), self.looks()), (2, 1))

    def test_after_the_declared_tries_the_hand_opens_goes_up_and_the_pick_is_tried_again(self):
        self.robot.creeping = _grasp.facts()['close_tries']
        out = pick(inputs='cube')
        self.assertTrue(out['isdone'], out)
        self.assertEqual((self.closes(), self.looks()), (_grasp.facts()['close_tries'] + 1, 2))
        moves = self.robot.motions
        first_open_after = moves.index(('grip', 'left', 'open'), moves.index(('grip', 'left', 'close')))
        self.assertEqual(moves[first_open_after + 1][2][2], ABOVE_Z)      # straight up from the object
        self.assertEqual(moves[first_open_after + 2], ('movej', 'left', 'ready'))

    def test_another_close_failure_is_not_squeezed_again(self):
        self.robot.close_stops_at = CLOSED_RAD
        self.robot.fail = lambda c: 'motor fault' if c == ('grip', 'left', 'close') else None
        self.assertFalse(pick(inputs='cube')['isdone'])
        self.assertEqual((self.closes(), self.looks()), (1, 1))


class TrialsTest(RetryCase):
    def test_a_miss_is_tried_again_with_a_new_look(self):
        stops = iter([CLOSED_RAD, 0.6])

        def next_close(call):
            if call == ('grip', 'left', 'close'):
                self.robot.close_stops_at = next(stops)
        self.robot.on_call = next_close
        out = pick(inputs='cube')
        self.assertTrue(out['isdone'], out)
        self.assertEqual((self.closes(), self.looks()), (2, 2))

    def test_no_new_attempt_when_the_arm_cannot_get_back_to_rest(self):
        self.robot.close_stops_at = CLOSED_RAD
        self.robot.fail = lambda c: ('stopped' if c[0] == 'movej' and ('grip', 'left', 'close') in self.robot.calls
                                     else None)
        out = pick(inputs='cube')
        self.assertIn('could not grasp', out['msg'])
        self.assertIn('stopped', out['msg'])
        self.assertEqual(self.looks(), 1)

    def test_the_number_of_trials_is_a_parameter(self):
        self.robot.close_stops_at = CLOSED_RAD
        self.assertIn('could not grasp', pick(inputs='cube', trials='1')['msg'])
        self.assertEqual(self.looks(), 1)
        self.assertFalse(pick(inputs='cube', trials=0)['isdone'])

    def test_an_object_gone_after_the_miss_ends_with_the_grasp_failure(self):
        self.robot.close_stops_at = CLOSED_RAD

        def knocked_away(call):
            if call == ('grip', 'left', 'close'):
                self.robot.items.clear()
        self.robot.on_call = knocked_away
        out = pick(inputs='cube')
        self.assertIn('could not grasp', out['msg'])
        self.assertIn('not found', out['msg'])
        self.assertEqual(self.closes(), 1)


class MissCodeTest(RetryCase):
    """Every way a missed grasp ends carries the code robot_agent used to read off the words: grasp_failed, never
    `software` (which would stop the run instead of recovering)."""

    def code(self):
        out = pick(inputs='cube')
        self.assertIn('could not grasp', out['msg'])
        return out['code']

    def test_empty_after_every_lift(self):
        self.robot.close_stops_at = CLOSED_RAD
        self.assertEqual(self.code(), 'grasp_failed')

    def test_fingers_that_never_settle(self):
        self.robot.creeping = 100
        self.assertEqual(self.code(), 'grasp_failed')

    def test_never_settling_and_no_way_back_above(self):
        self.robot.creeping = 100
        self.robot.fail = lambda c: ('in the way' if c[0] == 'movel' and ('grip', 'left', 'close') in self.robot.calls
                                     else None)
        self.assertEqual(self.code(), 'grasp_failed')


class StoppedAfterMissTest(RetryCase):
    """An e-stop or a cancel that arrives while a miss is being handled stays the code of the pick."""

    def refuse_way_back(self, code):
        """The fingers never settle, and the way back above is refused with `code`."""
        self.robot.creeping = 100
        movel = self.robot.movel

        def stopped_movel(node=None, arm='left', **params):
            if ('grip', 'left', 'close') in self.robot.calls:
                return {'isdone': False, 'code': code, 'msg': code}
            return movel(node, arm, **params)
        self.robot.movel = stopped_movel

    def refuse_new_look(self, code):
        """The first close is empty, and the look for the next attempt is refused with `code`."""
        self.robot.close_stops_at = CLOSED_RAD
        find = pick_module.find

        def stopped_find(**kwargs):
            if self.closes():
                return {'isdone': False, 'code': code, 'msg': code}
            return find(**kwargs)
        patcher = mock.patch.object(pick_module, 'find', stopped_find)
        patcher.start()
        self.addCleanup(patcher.stop)

    def code(self):
        out = pick(inputs='cube')
        self.assertIn('could not grasp', out['msg'])
        return out['code']

    def test_estop_on_the_way_back_above(self):
        self.refuse_way_back('estop')
        self.assertEqual(self.code(), 'estop')

    def test_cancel_on_the_way_back_above(self):
        self.refuse_way_back('cancelled')
        self.assertEqual(self.code(), 'cancelled')

    def test_estop_at_the_new_look(self):
        self.refuse_new_look('estop')
        self.assertEqual(self.code(), 'estop')

    def test_cancel_at_the_new_look(self):
        self.refuse_new_look('cancelled')
        self.assertEqual(self.code(), 'cancelled')


class GraspHeightTest(unittest.TestCase):
    def test_an_object_may_declare_how_deep_below_its_top_it_is_gripped(self):
        self.assertAlmostEqual(_grasp.grasp_offset({'top_m': 0.05}, 0.035), 0.015)
        self.assertAlmostEqual(_grasp.grasp_offset({'top_m': 0.05, 'grasp_depth_m': 0.015}, 0.035), 0.035)

    def test_the_tall_block_is_gripped_high(self):
        data = _grasp.facts()
        self.assertEqual(data['objects']['pick_block']['grasp_depth_m'], 0.015)


if __name__ == '__main__':
    unittest.main()
