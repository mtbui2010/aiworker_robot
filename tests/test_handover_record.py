"""What a saved handover episode means: the lagging joints, the redraw state, the raw form the exporter reads."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import json
import sys
import tempfile
import unittest
from pathlib import Path

SIM = Path(__file__).resolve().parents[1] / "sim"
sys.path.insert(0, str(SIM))

try:
    import mujoco
    import numpy as np

    from handover import export_lerobot, sampling
    from handover.config import MODEL_XML, load_config
    from handover.episode import CONTROL_HZ, Episode, Lag
    from handover.state import SceneState
    READY = MODEL_XML.is_file()
except ImportError:  # system python has no mujoco / opencv: the tests skip
    READY = False


@unittest.skipUnless(READY, "needs mujoco, opencv and sim/scripts/fetch_models.sh to have run")
class LagTest(unittest.TestCase):
    def test_a_step_command_is_followed_late_with_the_time_constant(self):
        lag = Lag([0.0], 0.7, delay_s=2 / CONTROL_HZ)
        out = [lag([1.0])[0] for _ in range(int(0.7 * CONTROL_HZ) + 2)]
        self.assertEqual(out[:2], [0.0, 0.0], "nothing moves during the dead time")
        self.assertAlmostEqual(out[-1], 1 - np.exp(-1), delta=0.01)

    def test_no_time_constant_follows_at_once(self):
        self.assertEqual(Lag([0.0], 0.0, delay_s=0.0)([1.0])[0], 1.0)


@unittest.skipUnless(READY, "needs mujoco, opencv and sim/scripts/fetch_models.sh to have run")
class SavedEpisodeTest(unittest.TestCase):
    def test_the_saved_scene_state_redraws_the_same_poses(self):
        config = load_config()
        episode = Episode(config, *sampling.scene(config, 2))
        state = SceneState(episode.model, config, {})
        episode.run(on_sample=state, stop_after="lift")
        with tempfile.TemporaryDirectory() as folder:
            state.save(Path(folder))
            z = np.load(Path(folder) / "scene_state.npz")
            frame = len(z["t"]) - 1
            data = mujoco.MjData(episode.model)
            for name, value in zip(z["joint_names"], z["joint_pos"][frame]):
                data.qpos[episode.model.joint(str(name)).qposadr[0]] = value
            mujoco.mj_kinematics(episode.model, data)
            mujoco.mj_camlight(episode.model, data)
            wrist = list(z["camera_names"]).index("wrist_l_cam")
            np.testing.assert_allclose(z["camera_pose"][frame, wrist, :3], data.cam_xpos[episode.model.camera("wrist_l_cam").id],
                                       atol=1e-6)
            bottle = list(z["body_names"]).index("pick_bottle")
            self.assertGreater(z["body_pose"][frame, bottle, 2], config["table"]["height_m"] + 0.1, "the lifted bottle")
            self.assertIn("clutter", json.loads(str(z["static_json"])))

    def test_the_raw_episode_keeps_command_as_action_and_joints_as_state(self):
        with tempfile.TemporaryDirectory() as folder:
            episode, raw = Path(folder) / "ep_0000", Path(folder) / "raw"
            episode.mkdir()
            state, action = np.arange(32.0).reshape(2, 16), -np.arange(32.0).reshape(2, 16)
            np.savez(episode / "streams.npz", t=np.array([0.0, 1 / 15]), state=state, action=action, body=np.zeros((2, 3)))
            (episode / "meta.json").write_text(json.dumps({"prompt": "bin the green bottle", "robot": "ffw_sg2", "fps": 15,
                                                           "joint_names": ["j"] * 16, "body_joints": ["a", "b", "c"]}))
            export_lerobot.raw_episode(episode, raw)
            z = np.load(raw / "streams.npz")
            np.testing.assert_array_equal(z["state"], state)
            np.testing.assert_array_equal(np.c_[z["action_leader_l"], z["action_leader_r"]], action)
            self.assertTrue((raw / "DONE").is_file())


if __name__ == "__main__":
    unittest.main()
