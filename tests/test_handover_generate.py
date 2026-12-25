"""Unattended generation and the places outside the demos: the pure decisions (GPU or CPU, parts, joining, regions)."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import sys
import unittest
from pathlib import Path

SIM = Path(__file__).resolve().parents[1] / "sim"
sys.path.insert(0, str(SIM))

from handover import generate, join_parts  # noqa: E402

try:
    from handover import outside, sampling
    READY = True
except ImportError:  # system python without numpy: those tests skip
    READY = False


class GenerateTest(unittest.TestCase):
    def test_the_gpu_is_busy_with_a_training_run_or_too_little_room_and_own_programs_do_not_count(self):
        programs = generate.computing("10, 264\n11, 7700\n12, 500\n", {12})
        self.assertEqual(programs, [(10, 264), (11, 7700)])
        self.assertFalse(generate.busy(programs, lambda pid: "llama-server"))
        self.assertTrue(generate.busy(programs, {10: "speaches", 11: "python lerobot_train.py"}.get))
        self.assertTrue(generate.busy([(11, 13000)], lambda pid: "llama-server"))
        self.assertFalse(generate.busy(generate.computing("", set()), lambda pid: ""))

    def test_beside_training_the_gpu_is_busy_only_when_it_is_full(self):
        command = {11: "python lerobot_train.py"}.get
        self.assertTrue(generate.busy([(11, 7000)], command))
        self.assertFalse(generate.busy([(11, 7000)], command, beside_training=True))
        self.assertTrue(generate.busy([(11, 13000)], command, beside_training=True))

    def test_parts_keep_the_order_and_differ_by_one_at_most(self):
        groups = generate.split(list(range(10)), 4)
        self.assertEqual(sum(groups, []), list(range(10)))
        self.assertEqual([len(g) for g in groups], [3, 3, 2, 2])

    def test_joined_episodes_are_renumbered_in_part_order(self):
        parts = [{"1": "b", "0": "a"}, {"0": "c"}]
        self.assertEqual(join_parts.joined_index(parts), {0: "a", 1: "b", 2: "c"})


@unittest.skipUnless(READY, "needs numpy")
class PlacesTest(unittest.TestCase):
    SQUARE = [(0, 0), (1, 0), (1, 1), (0, 1)]

    def test_distance_to_the_real_places_is_zero_inside_and_grows_outside(self):
        self.assertEqual(outside.distance_to_hull((0.5, 0.5), self.SQUARE), 0.0)
        self.assertAlmostEqual(outside.distance_to_hull((1.2, 0.5), self.SQUARE), 0.2)

    def test_a_place_needs_table_all_round_it(self):
        outlines = {"t": [[0, 0], [1, 0], [1, 1], [0, 1]]}
        self.assertTrue(outside.on_table((0.5, 0.5), outlines))
        self.assertFalse(outside.on_table((0.99, 0.5), outlines))

    def test_a_drawn_place_stays_in_its_cell_and_repeats_with_the_seed(self):
        cells = [[0.4, 0.1], [0.6, 0.5]]
        for seed in range(100):
            x, y = sampling.from_cells(cells, 0.02, seed)
            self.assertTrue(any(abs(x - a) <= 0.0101 and abs(y - b) <= 0.0101 for a, b in cells), (x, y))
        self.assertEqual(sampling.from_cells(cells, 0.02, 5), sampling.from_cells(cells, 0.02, 5))


if __name__ == "__main__":
    unittest.main()
