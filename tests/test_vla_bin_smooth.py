"""vla_bin `smooth`: a moving average of the arm targets damps the policy's step-to-step noise; the grippers are not smoothed (0: off, larger: smoother)."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import unittest

import numpy as np

from aiworker_robot.skills import vla_bin
from test_vla_bin import FakeIO, run


def jitter(targets):
    """Median size of the second difference of a list of targets (the number used on the real runs: demos 0.010, SmolVLA 0.085)."""
    return float(np.median(np.linalg.norm(np.diff(np.array(targets), n=2, axis=0), axis=1)))


class SmoothOption(unittest.TestCase):
    def test_default_is_one_half_and_zero_means_off(self):  # the default was off until 2026-12-21 (a later change: SmolVLA runs jitter)
        self.assertEqual(vla_bin._smooth(None), 0.5)
        self.assertIsNone(vla_bin._smooth(0))

    def test_a_valid_weight_is_returned_as_a_float(self):
        self.assertEqual(vla_bin._smooth('0.3'), 0.3)

    def test_one_and_above_a_negative_and_text_are_refused(self):
        for bad in (1, -0.1, 1.5, 'abc'):
            with self.subTest(bad=bad), self.assertRaises(vla_bin.SkillError):
                vla_bin._smooth(bad)


class SmoothedTargets(unittest.TestCase):
    def sent_through(self, smooth, actions):
        """The targets that reach the robot when the policy's `actions` go through the run callback."""
        io = FakeIO()
        step = vla_bin._Run(io, True, smooth=smooth)
        for action in actions:
            step.act(action)
        return io.sent

    def noisy(self, ticks=40):
        rng = np.random.default_rng(0)
        base = np.asarray(FakeIO().read_state(), dtype=float)
        return [base + rng.normal(0.0, 0.01, base.shape) for _ in range(ticks)]

    def test_off_sends_the_policy_targets_as_they_are(self):
        actions = self.noisy()
        sent = self.sent_through(None, actions)
        self.assertEqual(len(sent), len(actions))
        for got, want in zip(sent, actions):
            np.testing.assert_allclose(got, want, atol=1e-6)

    def test_smoothing_damps_the_jitter_of_the_arm_targets(self):
        actions = self.noisy()
        self.assertLess(jitter(self.sent_through(0.7, actions)), 0.5 * jitter(self.sent_through(None, actions)))

    def test_the_first_target_is_not_changed_and_the_grippers_are_never_smoothed(self):
        actions = self.noisy()
        for index in vla_bin.GRIPPERS:
            actions[5][index] += 0.5  # a close command in the middle of the run
        step = vla_bin._Run(FakeIO(), False, smooth=0.7)  # the average itself, before the speed limit of the robot cuts a big move
        out = [step._smoothed(action) for action in actions]
        np.testing.assert_allclose(out[0], actions[0], atol=1e-9)
        for index in vla_bin.GRIPPERS:
            self.assertEqual(float(out[5][index]), float(actions[5][index]))
        arm = [i for i in range(len(actions[5])) if i not in vla_bin.GRIPPERS]
        self.assertFalse(np.allclose(out[5][arm], actions[5][arm]))  # the arm part is averaged

    def test_a_run_with_smooth_still_sends_and_ends_normally(self):
        result, _, io = run(seconds=1.0, smooth=0.7, require_done=False)
        self.assertTrue(result['ok'] if isinstance(result, dict) and 'ok' in result else result)
        self.assertGreater(len(io.sent), 0)


if __name__ == '__main__':
    unittest.main()
