"""When a `vla_bin` run is done (_vla_done) and what the skill does with it."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import unittest
from unittest import mock

import numpy as np

from aiworker_robot.skills import _vla_done as done_
from aiworker_robot.skills import vla_bin
from test_vla_bin import FakeClient, FakeIO, run

FPS = 15.0


def action(left_grip=0.0, right_grip=0.0, arm=0.0):
    a = np.full(16, arm, dtype=float)
    a[7], a[15] = left_grip, right_grip
    return a


def feed(tracker, steps):
    """Push (seconds, action) pairs; the first non-empty reason, else ''."""
    for seconds, act in steps:
        for _ in range(int(seconds * FPS)):
            reason = tracker.push(act)
            if reason:
                return reason
    return ''


class Tracker(unittest.TestCase):
    def test_a_gripper_that_closed_and_opened_and_then_stands_still_is_done(self):
        reason = feed(done_.DoneTracker(FPS), [(8, action(0.0)), (2, action(1.0)), (2, action(0.0)), (3, action(0.0, arm=0.0))])
        self.assertIn('left gripper closed and opened', reason)

    def test_the_right_gripper_counts_too(self):
        reason = feed(done_.DoneTracker(FPS), [(8, action()), (2, action(right_grip=1.0)), (6, action(right_grip=0.0))])
        self.assertIn('right gripper', reason)

    def test_a_closed_gripper_that_never_opens_is_not_done(self):
        self.assertEqual(feed(done_.DoneTracker(FPS), [(8, action()), (20, action(1.0))]), '')

    def test_no_cycle_is_not_done_however_still_the_arms_are(self):
        self.assertEqual(feed(done_.DoneTracker(FPS), [(30, action())]), '')

    def test_moving_arms_are_not_done(self):
        # the arms keep moving (0.1 rad every 0.2 s) through the whole run, the gripper closes at 8 s and opens at 10 s
        steps = [(0.2, action(1.0 if 8 <= 0.2 * i < 10 else 0.0, arm=0.1 * i)) for i in range(150)]
        self.assertEqual(feed(done_.DoneTracker(FPS), steps), '')

    def test_nothing_is_judged_in_the_first_seconds(self):
        # the cycle and the stillness happen within 5 s: too early to trust
        self.assertEqual(feed(done_.DoneTracker(FPS), [(1, action(1.0)), (1, action(0.0)), (3, action(0.0))]), '')


class Handover(unittest.TestCase):
    """The left hand picks, the right hand takes over and places: one gripper cycle is not the end while the other still holds."""

    def test_not_done_while_the_other_gripper_still_holds(self):
        steps = [(8, action()), (4, action(left_grip=1.0)), (2, action(1.0, 1.0)), (8, action(right_grip=1.0))]
        self.assertEqual(feed(done_.DoneTracker(FPS), steps), '')

    def test_done_once_every_closed_gripper_is_open_again(self):
        steps = [(8, action()), (4, action(left_grip=1.0)), (2, action(1.0, 1.0)), (4, action(right_grip=1.0)), (4, action())]
        self.assertIn('opened again', feed(done_.DoneTracker(FPS), steps))

    def test_the_small_wobble_of_a_finished_policy_counts_as_still(self):
        wobble = [(1 / FPS, action(0.0, arm=0.04 * (i % 2 * 2 - 1))) for i in range(90)]  # 0.08 rad peak to peak
        self.assertIn('stood still', feed(done_.DoneTracker(FPS), [(8, action()), (2, action(1.0))] + wobble))


def watch(check, steps):
    """Push (seconds, target grip, measured grip) of the left hand; the first non-empty reason, else ''."""
    for seconds, target, measured in steps:
        for _ in range(int(seconds * FPS)):
            reason = check.push(action(target), action(measured))
            if reason:
                return reason
    return ''


class MissedGrasp(unittest.TestCase):
    """Real logs: a held bottle stops the gripper near 0.72; an empty one closes past 1.0."""

    def test_a_gripper_that_closes_on_nothing_is_a_miss(self):
        reason = watch(done_.GraspCheck(FPS), [(3, 0.0, 0.0), (1, 1.0, 0.5), (1, 1.05, 1.05)])
        self.assertIn('left gripper closed on nothing', reason)

    def test_a_held_bottle_is_not_a_miss(self):
        self.assertEqual(watch(done_.GraspCheck(FPS), [(1, 1.0, 0.4), (10, 1.05, 0.73)]), '')

    def test_closing_fully_after_a_firm_hold_is_the_handover_not_a_miss(self):
        self.assertEqual(watch(done_.GraspCheck(FPS), [(1, 1.0, 0.4), (10, 1.05, 0.73), (3, 1.05, 1.05)]), '')

    def test_a_brief_hold_of_the_cap_then_nothing_is_a_miss(self):
        self.assertIn('nothing', watch(done_.GraspCheck(FPS), [(1, 1.0, 0.4), (4, 1.07, 0.82), (1, 1.07, 1.06)]))

    def test_the_next_closing_is_judged_again(self):
        steps = [(3, 1.0, 0.73), (2, 0.0, 0.0), (2, 1.05, 1.05)]
        self.assertIn('nothing', watch(done_.GraspCheck(FPS), steps))


class MissedGraspInTheSkill(unittest.TestCase):
    def test_a_missed_grasp_ends_the_run_as_a_failure(self):
        with mock.patch.object(vla_bin, 'GraspCheck') as check:
            check.return_value.push.return_value = 'the left gripper closed on nothing'
            result, _, io = run(miss=True)
        self.assertFalse(result['isdone'])
        self.assertIn('missed grasp', result['msg'])
        self.assertEqual(io.holds, 1)

    def test_the_grasp_is_not_judged_unless_asked(self):
        with mock.patch.object(vla_bin, 'GraspCheck') as check:
            run(seconds=1)
        check.assert_not_called()


class InTheSkill(unittest.TestCase):
    def test_the_default_limit_is_70_seconds(self):
        self.assertEqual(vla_bin.CONFIG['seconds'], 70.0)

    def test_a_run_that_is_done_early_says_why_and_stops(self):
        with mock.patch.object(vla_bin, 'DoneTracker') as tracker:
            tracker.return_value.push.side_effect = [''] * 3 + ['the left gripper closed and opened again, and the arms stood still for 2 s']
            result, _, io = run(seconds=30.0)
        self.assertTrue(result['isdone'], result['msg'])
        self.assertIn('closed and opened again', result['msg'])
        self.assertLess(len(io.sent), 40)  # it did not run the 30 s

    def test_a_run_that_reaches_the_limit_fails_by_default_and_says_it_was_not_confirmed_done(self):
        result, _, _ = run(seconds=1.0)
        self.assertFalse(result['isdone'], result['msg'])
        self.assertIn('time limit reached, not confirmed done', result['msg'])

    def test_require_done_makes_the_limit_a_failure(self):
        result, _, _ = run(seconds=1.0, require_done=True)
        self.assertFalse(result['isdone'])
        self.assertIn('not seen done', result['msg'])

    def test_stop_false_turns_the_early_end_off(self):
        with mock.patch.object(vla_bin, 'DoneTracker') as tracker:
            result, _, _ = run(seconds=1.0, stop=False)
        tracker.assert_not_called()
        self.assertTrue(result['isdone'], result['msg'])


if __name__ == '__main__':
    unittest.main()
