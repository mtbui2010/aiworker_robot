"""The evaluation loop: what the policy gets, how chunks become commands, what counts as a stage.

  <mujoco python> -m unittest discover -s sim/handover/eval -t sim
"""
import ast
import io
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

try:
    import mujoco  # noqa: F401
    import numpy as np

    from handover.config import MODEL_XML, load_config
    from handover.episode import Episode
    from handover.eval import executor, policy_server, protocol, report, scenes, stages
    from handover.eval.loop import rollout
    from handover.eval.run import PolicyProcess, load_settings
    from handover.eval.videos import pick
    from handover.world import STATE_NAMES
    executor.real()
    READY = MODEL_XML.is_file()
except ImportError:  # no mujoco, or robot_body / vlaserve are not beside the repo
    READY = False

NEEDS = "needs mujoco, the fetched robot model, ../robot_body and ../vlaserve"


class StateOnly:
    """An observation without pictures (the replay does not look)."""

    def __init__(self, episode):
        self.data = episode.data
        self.addresses = [episode.model.joint(n).qposadr[0] for n in STATE_NAMES]

    def state(self):
        return np.array(self.data.qpos[self.addresses], np.float32)

    def images(self):
        return {}


@unittest.skipUnless(READY, NEEDS)
class IsolationTest(unittest.TestCase):
    def test_the_policy_process_imports_nothing_of_the_sim(self):
        tree = ast.parse((HERE / "policy_server.py").read_text())
        names = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        names |= {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        self.assertFalse([n for n in names if n.split(".")[0] in ("handover", "mujoco")], names)

    def test_a_trained_policy_is_sent_the_task_the_cameras_and_the_joints_only(self):
        client = PolicyProcess.__new__(PolicyProcess)
        client.protocol, client.task, client.replay, client.ms, client.n_action_steps = protocol, "t", False, [], 50
        asked = []
        client._ask = lambda header, arrays=None: asked.append((header, arrays)) or ({"ms": 1}, {"actions": None})
        client({"head": 1, "wrist_l": 2, "wrist_r": 3}, "joints", 7)
        self.assertEqual(asked[0][0], {"op": "chunk", "task": "t"})
        self.assertEqual(sorted(asked[0][1]), ["head", "state", "wrist_l", "wrist_r"])

    def test_the_loop_and_the_client_never_ask_the_judge(self):
        for name in ("executor.py", "policy_server.py"):
            self.assertNotIn("judge", (HERE / name).read_text().replace("never the judge", ""), name)


@unittest.skipUnless(READY, NEEDS)
class ProtocolTest(unittest.TestCase):
    def test_a_message_keeps_its_arrays(self):
        pipe = io.BytesIO()
        protocol.send(pipe, {"op": "chunk"}, {"a": np.arange(6, dtype=np.uint8).reshape(2, 3), "b": np.ones(4, np.float32)})
        pipe.seek(0)
        header, arrays = protocol.receive(pipe)
        self.assertEqual(header, {"op": "chunk"})
        self.assertEqual(arrays["a"].tolist(), [[0, 1, 2], [3, 4, 5]])
        self.assertEqual(arrays["b"].dtype, np.float32)
        self.assertEqual(protocol.receive(pipe), (None, {}))

    def test_the_replay_answers_from_the_step_of_the_observation_and_holds_the_last_action(self):
        replay = policy_server.Replay()
        replay.reset(0, {"actions": np.arange(60, dtype=np.float32)[:, None]})
        chunk = replay.chunk({"step": 20}, {})
        self.assertEqual((chunk[0, 0], chunk[-1, 0], len(chunk)), (20, 59, 50))


@unittest.skipUnless(READY, NEEDS)
class ChunkLoopTest(unittest.TestCase):
    def loop(self, latency, execute_steps=None):
        queue = executor.real()[0](execute_steps)
        return executor.ChunkLoop(queue, lambda step: (np.arange(step, step + 50)[:, None], 50), latency)

    def test_nothing_is_executed_until_the_first_chunk_arrives(self):
        loop = self.loop(3)
        self.assertEqual([None if a is None else int(a[0]) for a in (loop.tick() for _ in range(5))], [None] * 3 + [0, 1])

    def test_a_new_chunk_replaces_the_old_one_without_replaying_passed_actions(self):
        loop = self.loop(3)
        out = [int(a[0]) for a in (loop.tick() for _ in range(80)) if a is not None]
        self.assertEqual(loop.queue.execute_steps, 50)
        self.assertEqual(loop.refill_at, 25)
        self.assertGreaterEqual(loop.requests, 3)
        self.assertEqual(out, sorted(out), "time only goes forward")
        self.assertLessEqual(max(np.diff(out)), 1, "no jump over actions")

    def test_the_speed_limits_of_vla_bin_are_put_back(self):
        vla_bin = executor.real()[1]
        before = dict(vla_bin.CONFIG)
        with executor.speed_limits(vla_bin, False):
            self.assertEqual(vla_bin.CONFIG["arm_speed_limit"], executor.NO_CUT)
        self.assertEqual(vla_bin.CONFIG, before)


@unittest.skipUnless(READY, NEEDS)
class StageTest(unittest.TestCase):
    def test_a_brush_is_a_reach_not_a_grasp(self):
        tracker = stages.StageTracker()
        tracker.update({"t": 0.0, "left": {"a"}, "right": set(), "table": True})
        tracker.update({"t": 0.1, "left": {"a", "b"}, "right": set(), "table": True})
        verdict = {"held_by_left": False, "held_by_right": False, "in_box": False, "released": True, "success": False}
        out = tracker.result(verdict)
        self.assertEqual((out["reach"], out["grasp"]), (True, False))
        self.assertEqual(report.furthest(out), "grasp")

    def test_a_long_hold_is_a_grasp_and_a_tipped_free_bottle_is_knocked_over(self):
        tracker = stages.StageTracker()
        for k in range(20):
            tracker.update({"t": k / 30, "left": {"a", "b"}, "right": set(), "table": True})
        tracker.update({"t": 1.0, "left": set(), "right": set(), "table": True}, upright_cos=0.0)
        self.assertTrue(tracker.grasp and tracker.fell)

    def test_videos_show_successes_and_the_commonest_failure(self):
        base = dict.fromkeys(report.STAGE_NAMES, False)
        rows = [{**base, "name": "a", "reach": True}, {**base, "name": "b"}, {**base, "name": "c"},
                {**{n: True for n in report.STAGE_NAMES}, "name": "d"}]
        self.assertEqual([r["name"] for r in pick(rows, 2, 2)], ["d", "b", "c"])


@unittest.skipUnless(READY, NEEDS)
class SceneLookTest(unittest.TestCase):
    def test_a_scene_keeps_its_look_and_the_places_are_the_same_in_both(self):
        with mock.patch.dict(os.environ, {"HANDOVER_SCENE": "room"}):
            room = scenes.eval_scene(90000)
        with mock.patch.dict(os.environ, {"HANDOVER_SCENE": "photo"}):
            photo = scenes.eval_scene(90000)
        self.assertEqual((room["scene_look"], photo["scene_look"]), ("room", "photo"))
        self.assertEqual((room["bottle_xy"], room["box_pose"]), (photo["bottle_xy"], photo["box_pose"]))


@unittest.skipUnless(READY, NEEDS)
class ClosedLoopTest(unittest.TestCase):
    def test_replaying_the_experts_actions_through_the_loop_bins_the_bottle(self):
        config = load_config()
        xy, box = [0.6, 0.3], config["box"]["nominal_pose"]
        source = Episode(config, xy, box)
        self.assertTrue(source.run()["success"])
        replay = policy_server.Replay()
        replay.reset(0, {"actions": source.arrays()["action"].astype(np.float32)})
        settings = load_settings()
        episode = Episode(config, xy, box)
        result, log = rollout(episode, StateOnly(episode), lambda images, state, step: (replay.chunk({"step": step}, {}), 50),
                              settings["conditions"]["recorded"], {**settings, "time_limit_s": 27})
        self.assertTrue(result["success"], result)
        self.assertEqual(log["qpos"].shape[1], episode.model.nq)


if __name__ == "__main__":
    unittest.main()
