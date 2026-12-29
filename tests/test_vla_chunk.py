"""`chunk_smooth` and `seam_blend` (_vla_chunk): off by default; arm joints only; no lag; the seam between two chunks is cross-faded."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import unittest
from unittest import mock

import numpy as np

from aiworker_robot.skills import vla_bin
from aiworker_robot.skills._vla_chunk import ChunkFilter, smooth_chunk
from test_vla_bin import FakeClient, _has_vlaserve, run

GRIPPERS = vla_bin.GRIPPERS
ARM = [i for i in range(16) if i not in GRIPPERS]


def noisy(rows=30, seed=0):
    return np.random.default_rng(seed).normal(0.0, 0.01, (rows, 16))


def roughness(x):
    return float(np.median(np.linalg.norm(np.diff(x, n=2, axis=0), axis=1)))


def run_two(filt, first, second, taken, stale):
    """`taken` rows of the first chunk, then the second one from its row `stale`, as the executor does it."""
    a, b = filt.add(first), filt.add(second)
    return np.array([filt.take(row) for row in a[:taken]]), np.array([filt.take(row) for row in b[stale:]])


class Smooth(unittest.TestCase):
    def test_the_ends_and_the_grippers_are_untouched(self):
        raw = noisy()
        out = smooth_chunk(raw, GRIPPERS)
        np.testing.assert_array_equal(out[[0, 1, -2, -1]], raw[[0, 1, -2, -1]])
        np.testing.assert_array_equal(out[:, GRIPPERS], raw[:, GRIPPERS])
        self.assertLess(roughness(out[:, ARM]), 0.5 * roughness(raw[:, ARM]))

    def test_a_steady_turn_is_given_back_without_lag(self):
        t = np.arange(20.0)[:, None]
        path = np.repeat(0.002 * t * t - 0.01 * t, 16, axis=1)
        np.testing.assert_allclose(smooth_chunk(path, GRIPPERS), path, atol=1e-12)

    def test_a_chunk_of_one_action_stays(self):
        raw = noisy(1)
        np.testing.assert_array_equal(smooth_chunk(raw), raw)


class Seam(unittest.TestCase):
    def test_both_off_gives_the_chunk_back(self):
        first, second = noisy(seed=1), noisy(seed=2)
        a, b = run_two(ChunkFilter(15.0), first, second, 15, 6)
        np.testing.assert_array_equal(a, first[:15])
        np.testing.assert_array_equal(b, second[6:])

    def test_the_new_chunk_rises_over_the_old_rows_of_the_same_ticks(self):
        first, second = np.zeros((30, 16)), np.ones((30, 16))
        _, b = run_two(ChunkFilter(15.0, blend_s=0.3, skip=GRIPPERS), first, second, 15, 6)
        np.testing.assert_allclose(b[:6, 0], [1 / 6, 2 / 6, 3 / 6, 4 / 6, 5 / 6, 1.0])  # 0.3 s is 5 ticks
        np.testing.assert_array_equal(b[:, GRIPPERS], 1.0)  # a gripper follows the new chunk at once

    def test_the_old_rows_are_aligned_by_tick(self):
        path = np.repeat(np.arange(40.0)[:, None], 16, axis=1)
        _, b = run_two(ChunkFilter(15.0, blend_s=0.3, skip=GRIPPERS), path[:30], path[9:39], 15, 6)
        np.testing.assert_allclose(b, path[15:39])  # both chunks plan the same path: nothing changes

    def test_a_second_take_over_during_a_blend_starts_from_what_was_sent(self):
        filt = ChunkFilter(15.0, blend_s=0.3)
        a, b, c = (filt.add(np.full((20, 16), value)) for value in (0.0, 1.0, 1.0))
        sent = [filt.take(row)[0] for row in [*a[:5], *b[:2], *c[1:8]]]
        self.assertTrue(all(np.diff(sent) >= -1e-12))
        self.assertLess(float(np.abs(np.diff(sent)).max()), 0.5)
        self.assertEqual(sent[-1], 1.0)

    def test_an_old_chunk_that_ran_out_is_not_blended(self):
        a, b = run_two(ChunkFilter(15.0, blend_s=0.3), np.zeros((4, 16)), np.ones((10, 16)), 4, 2)
        np.testing.assert_array_equal(b, 1.0)


class Option(unittest.TestCase):
    def options(self, **kwargs):
        return vla_bin.run_options(False, None, True, True, None, False, None, None, None, False, **kwargs)

    def test_both_are_off_by_default(self):
        options = self.options()
        self.assertEqual((options['chunk_smooth'], options['seam_blend']), (False, 0.0))

    def test_words_and_numbers_are_read(self):
        options = self.options(chunk_smooth='true', seam_blend='0.3')
        self.assertEqual((options['chunk_smooth'], options['seam_blend']), (True, 0.3))

    def test_bad_values_are_refused(self):
        for bad in ({'seam_blend': -0.1}, {'seam_blend': 1.5}, {'seam_blend': 'abc'}, {'chunk_smooth': 'maybe'}):
            with self.subTest(bad=bad), self.assertRaises(vla_bin.SkillError):
                self.options(**bad)


@unittest.skipUnless(_has_vlaserve(), 'vlaserve client not installed and no checkout next to this repo')
class InARun(unittest.TestCase):
    def test_off_leaves_the_executor_alone(self):
        with mock.patch.object(vla_bin, 'ChunkFilter', side_effect=AssertionError('made although off')):
            result, _, io = run(seconds=0.5, require_done=False)
        self.assertGreater(len(io.sent), 0, result)

    def test_on_sends_sixteen_values_and_every_chunk_is_filtered(self):
        with mock.patch.object(ChunkFilter, 'add', autospec=True, side_effect=ChunkFilter.add) as add:
            result, client, io = run(client=FakeClient(), seconds=1.5, require_done=False, chunk_smooth=True, seam_blend=0.3)
        self.assertGreater(len(io.sent), 0, result)
        self.assertEqual({len(action) for action in io.sent}, {16})
        self.assertEqual(add.call_count, len(client.asked))

    def test_the_jump_stop_still_judges_what_comes_out(self):
        result, _, io = run(client=FakeClient(jump=1.0), seconds=1.0, chunk_smooth=True, seam_blend=0.3)
        self.assertIn('too far from the arm', str(result))
        self.assertEqual(len(io.sent), 0)


if __name__ == '__main__':
    unittest.main()
