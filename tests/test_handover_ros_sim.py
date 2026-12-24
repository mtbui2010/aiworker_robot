"""sim/handover/ros_sim.py: what the sim adds so that vla_bin runs on it, and that the judge stays on the sim's side."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import json
import math
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "sim"))

try:
    import mujoco  # noqa: F401
    import numpy as np
    import robot_body.simros  # noqa: F401

    from handover import ros_sim
    from handover.config import MODEL_XML, load_config
    from handover.episode import Episode
    from aiworker_robot.real.profile import load_real_profile
    READY = MODEL_XML.exists()
except ImportError:  # system python without numpy / mujoco / robot_body: the tests skip
    READY = False
NEEDS = "needs mujoco, robot_body and the SG2 model (make fetch-models)"


def plain_world():
    """A hand-over world without pictures (no real frames needed), bottle and box at their nominal places."""
    config = load_config()
    episode = Episode(config, config["task"]["bottle_positions"][0], config["box"]["nominal_pose"])
    return ros_sim.HandoverWorld(episode, config)


@unittest.skipUnless(READY, NEEDS)
class LinkTest(unittest.TestCase):
    def setUp(self):
        self.world = plain_world()
        self.link = ros_sim.make_link(load_real_profile("ffw_sg2"), self.world, ros_sim.condition_lags("as_run"))
        self.link.open()
        self.addCleanup(self.link.close)

    def ctrl(self, joint):
        with self.world.lock:
            return float(self.world.data.ctrl[self.link._indices[joint][1]])

    def test_a_streamed_point_follows_the_fitted_lag(self):
        from aiworker_robot.real.link import TrajectoryPoint
        joint, joints = "arm_l_joint1", ["arm_l_joint%d" % i for i in range(1, 8)] + ["gripper_l_joint1"]
        with self.world.lock:
            start = self.link._measured()
        target = dict(start, **{joint: start[joint] + 0.3})
        began = self.world.now()
        self.link.send_trajectory("arm_l_controller", joints, [TrajectoryPoint({j: target[j] for j in joints}, 0.1)])
        while self.world.now() - began < 0.3:  # one time constant of as_run
            time.sleep(0.002)
        with self.world.lock:
            elapsed, ctrl = self.world.data.time - began, self.ctrl(joint)
        self.assertAlmostEqual((ctrl - start[joint]) / 0.3, 1 - math.exp(-elapsed / 0.3), delta=0.06)

    def test_there_is_no_base_and_the_scene_is_served_without_object_positions(self):
        self.assertFalse(self.link.has_base())
        self.assertEqual(self.world.items(), {})


@unittest.skipUnless(READY, NEEDS)
class TopicTest(unittest.TestCase):
    def setUp(self):
        from robot_body.simros.bridge import SimRosBridge
        from robot_body.simros.transport import FakeTransport
        self.applied = []
        backend = type("Backend", (), {
            "estop": lambda s: False,
            "apply_joint_trajectory": lambda s, controller, names, points: self.applied.append(controller)})()
        self.transport = FakeTransport()
        self.bridge = SimRosBridge(ros_sim.sim_body(), backend, self.transport)
        self.bridge.start()
        ros_sim.take_leader_topics(self.bridge)

    def test_every_camera_vla_bin_reads_is_published(self):
        from aiworker_robot.skills.vla_bin import CONFIG
        for topic in CONFIG["cameras"].values():
            self.assertIn(topic, self.transport.publishers)

    def test_the_command_topics_of_vla_bin_reach_the_arm_controllers(self):
        from aiworker_robot.skills._vla_io import COMMAND_TOPICS, SIDE_JOINTS
        for side, letter in (("left", "l"), ("right", "r")):
            _, callback = self.transport.subscriptions[COMMAND_TOPICS[side]]
            callback({"joint_names": SIDE_JOINTS[side][:1], "points": [{"positions": [0.1 if side == "left" else -0.1],
                                                                        "time_from_start": 0.1}]})
            self.assertEqual(self.applied[-1], "arm_%s_controller" % letter)


@unittest.skipUnless(READY, NEEDS)
class VerdictStaysInTheSimTest(unittest.TestCase):
    def test_the_judge_writes_its_verdict_to_the_file(self):
        world = plain_world()
        with tempfile.TemporaryDirectory() as folder:
            world.referee = ros_sim.Referee(world.episode, Path(folder) / "verdict.json", extra=lambda: {"seed": 1})
            world.step(30)
            out = json.loads((Path(folder) / "verdict.json").read_text())
        self.assertEqual((out["success"], out["seed"]), (False, 1))

    def test_no_route_of_the_service_speaks_of_the_verdict(self):
        from aiworker_robot.real.service import RealService
        service = object.__new__(RealService)
        for _, path, _ in service.routes():
            self.assertNotRegex(path, "judge|verdict|score|stage")


class AgentNeverReadsTheJudgeTest(unittest.TestCase):
    def test_nothing_of_the_agent_imports_the_judge_or_the_evaluation(self):
        for path in (REPO / "aiworker_robot").rglob("*.py"):
            text = path.read_text(encoding="utf-8")
            self.assertNotRegex(text, r"(from|import) +handover|handover\.(judge|eval)|verdict\.json", str(path))


if __name__ == "__main__":
    unittest.main()
