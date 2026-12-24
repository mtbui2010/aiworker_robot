"""vla_bin's stood-still rule waits for the right hand: the stillness is counted only while the right gripper is open, so a run
does not end on the first tick of an opening (the hold() after it would keep the bottle). Pure numbers: no robot."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import unittest

import numpy as np

from aiworker_robot.skills._vla_done import GRIPPERS, DoneTracker

FPS = 15
LEFT, RIGHT = GRIPPERS
OPENING = [0.76, 0.57, 0.51, 0.42, 0.35, 0.32, 0.28]  # the right target at the end of real run 20261221_083123


def action(left=0.0, right=0.0):
    a = np.zeros(16)  # the arms never move in these tests
    a[LEFT], a[RIGHT] = left, right
    return a


def handover():
    """The left grasps, the right takes, the left lets go, then the right waits still over the box with the bottle."""
    return [action()] * (5 * FPS) + [action(left=1.0)] * (3 * FPS) + [action(1.0, 1.0)] * (2 * FPS) + [action(right=1.0)] * (5 * FPS)


def push_all(tracker, actions):
    """Push the actions; (number of the first one that ends the run or None, its reason)."""
    for tick, step in enumerate(actions):
        reason = tracker.push(step)
        if reason:
            return tick, reason
    return None, ''


class StillWhileHolding(unittest.TestCase):
    def test_the_run_does_not_end_while_the_right_gripper_is_still_opening(self):
        end, _ = push_all(DoneTracker(FPS), handover() + [action(right=value) for value in OPENING])
        self.assertIsNone(end)

    def test_the_run_ends_still_seconds_after_the_right_gripper_is_open(self):
        before = handover() + [action(right=value) for value in OPENING[:-1]]
        end, reason = push_all(DoneTracker(FPS), before + [action(right=OPENING[-1])] * (5 * FPS))
        self.assertIn('stood still', reason)
        self.assertEqual(end - len(before) + 1, 2 * FPS)  # a full still window of open-gripper ticks

    def test_a_right_gripper_that_closes_only_partly_again_still_holds(self):
        steps = handover() + [action(right=0.28)] * 3 + [action(right=0.6)] * (10 * FPS)
        end, _ = push_all(DoneTracker(FPS), steps)
        self.assertIsNone(end)

    def test_with_the_release_rule_the_drop_ends_the_run(self):
        _, reason = push_all(DoneTracker(FPS, release_seconds=1.0), handover() + [action(right=0.1)] * (5 * FPS))
        self.assertIn('dropped the bottle', reason)


if __name__ == '__main__':
    unittest.main()
