"""The handover realism switches: off leaves the frame and the scene alone, on changes only its own thing."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import sys
import unittest
from pathlib import Path

SIM = Path(__file__).resolve().parents[1] / "sim"
sys.path.insert(0, str(SIM))

from handover.config import load_config  # noqa: E402

try:
    import numpy as np

    from handover import realism
    READY = True
except ImportError:  # system python without numpy / opencv: the tests skip
    READY = False

PLAIN_LOOK = {}


@unittest.skipUnless(READY, "needs numpy and opencv")
class RealismSwitchTest(unittest.TestCase):
    def setUp(self):
        self.config = load_config()
        self.image = np.random.default_rng(0).integers(0, 255, (60, 80, 3), dtype=np.uint8)

    def pipeline(self, switches, camera="head_cam"):
        values = realism.draw(self.config, realism.parse(switches), seed=3)
        return realism.ImagePipeline(PLAIN_LOOK, 1.0, values, camera, seed=3)

    def test_everything_off_returns_the_render_unchanged(self):
        self.assertEqual(realism.draw(self.config, set(), 1), {})
        np.testing.assert_array_equal(self.pipeline("")(self.image), self.image)

    def test_each_image_switch_changes_the_picture(self):
        for switch in ("photometric", "noise", "jpeg"):
            with self.subTest(switch=switch):
                self.assertFalse(np.array_equal(self.pipeline(switch)(self.image), self.image))

    def test_motion_blur_mixes_in_the_previous_frame_only(self):
        pipeline = self.pipeline("motion_blur")
        np.testing.assert_array_equal(pipeline(np.zeros_like(self.image)), 0)
        second = pipeline(np.full_like(self.image, 200))
        self.assertTrue(0 < second.mean() < 200)

    def test_scene_switches_change_only_their_own_part_and_not_the_loaded_config(self):
        before = load_config()
        values = realism.draw(self.config, {"camera_pose"}, 5)
        config = realism.scene_config(self.config, values)
        self.assertNotEqual(config["cameras"]["head_cam"]["pos"], before["cameras"]["head_cam"]["pos"])
        self.assertEqual(config["table"]["height_m"], before["table"]["height_m"])
        self.assertEqual(config["cameras"]["overview"], before["cameras"]["overview"])
        self.assertEqual(self.config, before)

    def test_the_same_seed_draws_the_same_values(self):
        a, b = (realism.draw(self.config, realism.parse("all"), 9) for _ in range(2))
        self.assertEqual(a, b)

    def test_an_unknown_switch_is_an_error(self):
        with self.assertRaises(ValueError):
            realism.parse("noise,fog")


if __name__ == "__main__":
    unittest.main()
