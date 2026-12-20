"""vla_bin ends release_seconds after the right gripper dropped the bottle (closed after the left one let go, then opened), also while the
arms move; the default of the options is smooth 0.5 and release 1 s. Pure numbers: no robot."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import unittest

import numpy as np

from aiworker_robot.skills import vla_bin
from aiworker_robot.skills._vla_done import GRIPPERS, DoneTracker

FPS = 15
LEFT, RIGHT = GRIPPERS


def script(events, seconds=40):
    """Actions at 15 Hz; `events` = {gripper index: [(from second, value), ...]}; the arms keep moving (never still)."""
    ticks = []
    for tick in range(int(seconds * FPS)):
        action = np.zeros(16)
        action[[i for i in range(16) if i not in GRIPPERS]] = 0.2 * np.sin(tick / 7.0)  # a moving arm: the stillness rule cannot fire
        for index, steps in events.items():
            for start, value in steps:
                if tick >= start * FPS:
                    action[index] = value
        ticks.append(action)
    return ticks


def first_end(actions, **options):
    tracker = DoneTracker(FPS, **options)
    for tick, action in enumerate(actions):
        if tracker.push(action):
            return tick / FPS
    return None


HANDOVER = {LEFT: [(5, 1.0), (18, 0.1)], RIGHT: [(16, 1.0), (22, 0.1)]}  # the left grasps, the right takes, the left lets go, the right drops


class ReleaseRule(unittest.TestCase):
    def test_the_run_ends_one_second_after_the_drop_while_the_arms_still_move(self):
        end = first_end(script(HANDOVER), release_seconds=1.0)
        self.assertIsNotNone(end)
        self.assertAlmostEqual(end, 23.0, delta=0.2)

    def test_without_the_rule_the_moving_arms_never_end_the_run(self):
        self.assertIsNone(first_end(script(HANDOVER)))

    def test_a_short_spike_of_the_right_target_is_not_a_closing(self):
        spike = {LEFT: [(5, 1.0), (18, 0.1)], RIGHT: [(16, 1.0), (16.2, 0.1)]}  # above 0.8 for 0.2 s only
        self.assertIsNone(first_end(script(spike), release_seconds=1.0))

    def test_the_right_gripper_opening_before_the_left_let_go_is_not_a_drop(self):
        early = {LEFT: [(5, 1.0), (30, 0.1)], RIGHT: [(16, 1.0), (22, 0.1)]}  # the left still holds at the right's opening
        self.assertIsNone(first_end(script(early), release_seconds=1.0))

    def test_a_second_grasp_after_the_drop_is_too_late_to_matter(self):
        again = {LEFT: [(5, 1.0), (18, 0.1), (27, 1.0)], RIGHT: [(16, 1.0), (22, 0.1)]}
        end = first_end(script(again), release_seconds=1.0)
        self.assertLess(end, 27)


class Defaults(unittest.TestCase):
    def test_the_defaults_are_smooth_one_half_and_release_one_second(self):
        self.assertEqual(vla_bin._smooth(None), 0.5)
        self.assertEqual(vla_bin._release(None), 1.0)

    def test_one_turns_smooth_off_and_zero_turns_release_off(self):
        self.assertIsNone(vla_bin._smooth(1))
        self.assertIsNone(vla_bin._release(0))

    def test_a_value_out_of_range_is_refused(self):
        for bad in (-1, 31, 'abc'):
            with self.subTest(bad=bad), self.assertRaises(vla_bin.SkillError):
                vla_bin._release(bad)
        for bad in (0, 1.5):
            with self.subTest(bad=bad), self.assertRaises(vla_bin.SkillError):
                vla_bin._smooth(bad)


if __name__ == '__main__':
    unittest.main()
