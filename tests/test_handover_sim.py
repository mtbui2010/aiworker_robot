"""One whole handover episode in the physics (no pictures), and what the scene must hold. Needs mujoco and the model."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import sys
import unittest
from pathlib import Path

SIM = Path(__file__).resolve().parents[1] / "sim"
sys.path.insert(0, str(SIM))

try:
    import mujoco  # noqa: F401
    import numpy as np

    from handover import sampling
    from handover.config import MODEL_XML, load_config
    from handover.episode import Episode
    READY = MODEL_XML.is_file()
except ImportError:  # system python has no mujoco: the tests skip
    READY = False


@unittest.skipUnless(READY, "needs mujoco and sim/scripts/fetch_models.sh to have run")
class HandoverSceneTest(unittest.TestCase):
    def test_nothing_welds_the_bottle_to_a_hand(self):
        config = load_config()
        model = Episode(config, *sampling.scene(config, 0)).model
        bottle = model.body("pick_bottle").id
        welds = [i for i in range(model.neq) if model.eq_type[i] != mujoco.mjtEq.mjEQ_JOINT]
        self.assertEqual(welds, [], "only the gripper finger couplings may be equality constraints")
        self.assertEqual(model.body_gravcomp[bottle], 0.0, "the bottle keeps its weight")
        self.assertEqual(model.body_mocapid[bottle], -1)

    def test_the_cameras_have_the_real_image_shapes(self):
        cameras = load_config()["cameras"]
        self.assertEqual(cameras["head_cam"]["size"], [672, 376])
        self.assertEqual(cameras["wrist_l_cam"]["size"], [424, 240])
        self.assertEqual(cameras["wrist_r_cam"]["size"], [424, 240])

    def test_random_scenes_stay_inside_the_range_of_the_demos(self):
        config = load_config()
        polygon = sampling.hull(config["task"]["bottle_positions"])
        for seed in range(200):
            xy, box = sampling.scene(config, seed)
            self.assertTrue(sampling.inside(xy, polygon), (seed, xy))
            for key, value in zip(("x", "y", "yaw"), box):
                low, high = config["box"]["pose_range"][key]
                self.assertTrue(low <= value <= high, (seed, key, value))


@unittest.skipUnless(READY, "needs mujoco and sim/scripts/fetch_models.sh to have run")
class HandoverEpisodeTest(unittest.TestCase):
    def test_one_episode_from_pick_to_box_succeeds_and_is_recorded_at_15_hz(self):
        config = load_config()
        episode = Episode(config, *sampling.scene(config, 1))
        verdict = episode.run()
        self.assertTrue(verdict["success"], verdict)
        log = episode.arrays()
        self.assertEqual(log["state"].shape[1], 16)
        self.assertEqual(log["action"].shape, log["state"].shape)
        self.assertEqual(log["body"].shape[1], 3)
        np.testing.assert_allclose(np.diff(log["t"]), 1 / 15, atol=1e-6)
        self.assertGreater(log["bottle"][:, 2].max(), config["table"]["height_m"] + 0.2, "the bottle was carried")

    def test_grippers_that_stay_open_move_nothing_and_fail(self):
        config = load_config()
        config["gripper"]["close_rad"] = 0.0  # the same motions with nothing to hold the bottle: contact physics only
        episode = Episode(config, *sampling.scene(config, 1))
        verdict = episode.run()
        self.assertFalse(verdict["success"])
        self.assertIn("left hand never held", verdict["reason"])
        self.assertLess(episode.arrays()["bottle"][:, 2].max(), config["table"]["height_m"] + 0.15)

    def test_a_bottle_out_of_reach_is_reported_as_a_failure(self):
        config = load_config()
        _, box = sampling.scene(config, 1)
        verdict = Episode(config, [0.80, 0.55], box).run()
        self.assertFalse(verdict["success"], verdict)


if __name__ == "__main__":
    unittest.main()
