"""robot_body's shared behaviour suite on the AI Worker: its robot.yaml, its MuJoCo scene and its API class.

Run with a python that has mujoco and pytest (the model must be downloaded: make fetch-models).
The moved part is the left wrist roll. The world starts with the lift at the top: at the ready height (-0.3 m) the
hands rest on the bench of this scene (as they did before the unified service), so no joint there is free to judge.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
pytest.importorskip("mujoco")  # these need the engine
pytest.importorskip("robot_body.unified")
if not (ROOT / "sim" / "third_party").exists():
    pytest.skip("the robot model is not downloaded (make fetch-models)", allow_module_level=True)

from robot_body.unified.behaviour import Scenarios, arm_rig  # noqa: E402
from robot_body.unified.declaration import load_declaration  # noqa: E402

from aiworker_robot.mujoco_driver import AiworkerMujocoDriver  # noqa: E402
from aiworker_robot.service import AiworkerAPI  # noqa: E402

JOINT = "arm_l_joint7"


class TestAiworkerMujoco(Scenarios):
    def make_rig(self):
        declaration = load_declaration(ROOT / "robot.yaml", "ffw_bg2", "mujoco")
        driver = AiworkerMujocoDriver(declaration, scene="workbench_pick_place", realtime=False)
        driver.ready_pose["lift_joint"] = 0.0  # hands clear of the bench
        driver.reset()
        rig = arm_rig(declaration, driver, joint=JOINT)
        rig.api = AiworkerAPI(declaration, driver)  # what the service serves, not the plain core API
        return rig

    def test_a_base_command_is_said_to_be_unsupported(self):
        rig = self.rig()
        result = rig.run(("base", "move_relative", {"x": 0.1, "y": 0.0, "yaw": 0.0}))
        assert (result.status, result.code) == ("unsupported", "unsupported"), result

    def test_over_limit_is_rejected_for_the_lift_and_the_head_too(self):
        rig = self.rig()
        before = rig.position()
        for targets in ({"lift_joint": -0.9}, {"head_joint1": 2.0}):
            result = rig.run(("joints", "move", {"targets": targets}))
            assert (result.status, result.code) == ("rejected", "unreachable"), result
        assert rig.position() == before
