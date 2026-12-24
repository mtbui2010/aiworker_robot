"""The "room" look of the handover scene: a switch that is off by default, and the pure geometry behind its pictures."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import json
import sys
import unittest
from pathlib import Path

SIM = Path(__file__).resolve().parents[1] / "sim"
sys.path.insert(0, str(SIM))

from handover import room_look  # noqa: E402
from handover.config import HERE, load_config  # noqa: E402

try:
    import numpy as np

    from handover import room_project
    READY = True
except ImportError:  # system python without numpy / opencv: the tests skip
    READY = False

RAW = json.loads((HERE / "config.json").read_text())


class RoomSwitchTest(unittest.TestCase):
    def test_the_default_look_leaves_every_configured_number_alone(self):
        config = load_config()
        self.assertEqual(config["scene_look"], "photo")
        self.assertEqual({k: v for k, v in config.items()}, RAW)

    def test_the_room_look_takes_the_measured_values_and_leaves_the_input_alone(self):
        config = room_look.apply(RAW, "room")
        measured = RAW["room"]["measured"]
        self.assertEqual(config["box"]["size_m"], measured["box_size_m"])
        self.assertEqual(config["bottle"]["body_height_m"], measured["bottle"]["body_height_m"])
        self.assertEqual(config["cameras"]["head_cam"], RAW["cameras"]["head_cam"])
        self.assertEqual(config["cameras"]["wrist_l_cam"]["focal_px"], RAW["room"]["cameras"]["wrist_l_cam"]["focal_px"])
        self.assertEqual(RAW["scene_look"], "photo")

    def test_the_collision_radius_of_the_bottle_is_the_same_in_both_looks(self):
        self.assertEqual(room_look.apply(RAW, "room")["bottle"]["body_radius_m"], RAW["bottle"]["body_radius_m"])

    def test_an_unknown_look_is_an_error(self):
        with self.assertRaises(ValueError):
            room_look.apply(RAW, "photoreal")


@unittest.skipUnless(READY, "needs numpy and opencv")
class ProjectionTest(unittest.TestCase):
    FLOOR = [[1, 1, 0], [1, -1, 0], [-1, -1, 0], [-1, 1, 0]]

    def test_a_surface_faces_its_visible_side(self):
        np.testing.assert_allclose(room_project.normal_of(self.FLOOR), [0, 0, 1])

    def test_one_odd_view_does_not_reach_the_picture(self):
        seen = np.ones((2, 2), bool)
        quality = np.ones((2, 2), np.float32)
        wall = np.full((2, 2, 3), 100.0, np.float32)
        hand = np.full((2, 2, 3), 250.0, np.float32)
        picture, covered = room_project.combine([(wall, seen, quality), (wall, seen, quality), (hand, seen, quality * 1.5)])
        np.testing.assert_allclose(picture, 100.0)
        self.assertTrue(covered.all())

    def test_texels_no_view_shows_take_the_colour_around_them(self):
        picture = np.full((32, 32, 3), 80.0, np.float32)
        seen = np.ones((32, 32), bool)
        seen[10:20, 10:20] = False
        picture[~seen] = 0
        np.testing.assert_allclose(room_project.fill_unseen(picture, seen)[15, 15], 80.0, atol=1.0)


if __name__ == "__main__":
    unittest.main()
