"""Real run of the Isaac path of the AI Worker with a FAKE world (no Isaac, no GPU, no docker, no network).

Usage (the env with mujoco; robot_body and robot_agent on PYTHONPATH):
  PYTHONPATH=<robot_body>:<robot_agent> python docs/explain/tools/isaac_path_demo.py
Each case has a PREDICTION written from reading the code, then the result and "match".
Used by docs/explain/33_isaac_path.md. Needs sim/third_party (make fetch-models).
"""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]  # this repo
sys.path.insert(0, str(ROOT))  # the package aiworker_robot
sys.path.insert(0, str(ROOT / "sim" / "scripts"))  # scene_loader, as the driver expects

from robot_body.unified.declaration import load_declaration  # noqa: E402
from robot_body.unified.driver import DriverError  # noqa: E402

from aiworker_robot import isaac_driver  # noqa: E402
from aiworker_robot.mujoco_driver import AiworkerMujocoDriver, RgbdUnsupported  # noqa: E402


class FakeWorld:
    """Stands in for PhysX and the renderer: joints follow their targets, free bodies stay put."""

    def __init__(self, driver):
        self.driver = driver
        driver._addresses = driver._joint_addresses()  # where each joint lives in the MuJoCo data
        joints, roots = driver._values(*driver._addresses)  # the state the stage starts from
        self.joints = {name: list(state) for name, state in joints.items()}
        self.roots, self.closed_with = dict(roots), None

    def set_targets(self, positions, velocities):
        self.positions = dict(positions)  # kept; this fake does not move

    def step(self):
        pass  # no physics

    def read(self):
        return {n: tuple(s) for n, s in self.joints.items()}, dict(self.roots)

    def write(self, joints, roots):
        self.joints.update({n: list(s) for n, s in joints.items()})
        self.roots.update(roots)

    def render(self, names):
        return {n: (640, 480, bytes(640 * 480 * 3)) for n in names}  # black pictures

    def stage_manifest(self):
        from robot_body.unified.isaac.content import content_manifest
        # the stage holds exactly what the compiled scene says
        return content_manifest(self.driver.model, self.driver.declared["camera"]["cameras"])

    def alive(self):
        return True

    def close(self, exit_code=0):
        self.closed_with = exit_code  # the real one may END the process here


class SlippedWorld(FakeWorld):
    """A stage whose first geom sits 1 cm away from the scene: parity must refuse it."""

    def stage_manifest(self):
        manifest = super().stage_manifest()
        geom = manifest["geoms"][0]
        geom["pos"] = [geom["pos"][0] + 0.01, geom["pos"][1], geom["pos"][2]]
        return manifest


def declaration():
    return load_declaration(ROOT / "robot.yaml", backend="issac")


def say(label, prediction, result, ok):
    print(f"{label}\n  prediction: {prediction}\n  result:     {result}\n  match:      {ok}\n", flush=True)


def case_what_it_builds(folder):
    os.environ["ISSAC_OUT"] = folder
    driver = isaac_driver.build(declaration(), world_factory=FakeWorld)
    report = (Path(folder) / "parity.json").read_text()
    import json
    report = json.loads(report)
    result = (f"class={type(driver).__name__} is_mujoco_driver={isinstance(driver, AiworkerMujocoDriver)} "
              f"device={driver.device} scene={driver.scene_file.name} "
              f"compared={report['compared']} differences={len(report['differences'])} "
              f"files={sorted(p.name for p in Path(folder).iterdir())}")
    say("1. build with a fake world",
        "class IsaacAiworkerMujocoDriver, a MuJoCo driver, device isaac, scene workbench_pick_place.xml, "
        "differences 0, parity.json written to ISSAC_OUT", result,
        type(driver).__name__ == "IsaacAiworkerMujocoDriver" and driver.device == "isaac"
        and report["differences"] == [] and driver.scene_file.name == "workbench_pick_place.xml")
    driver.close()


def case_scene_choice():
    os.environ["SCENE"] = "bin_sorting"
    try:
        driver = isaac_driver.build(declaration(), world_factory=FakeWorld)
    finally:
        os.environ.pop("SCENE")
    say("2. SCENE=bin_sorting",
        "the scene file is bin_sorting.xml (the environment wins over robot.yaml)", driver.scene_file.name,
        driver.scene_file.name == "bin_sorting.xml")
    driver.close()


def case_stage_differs():
    try:
        isaac_driver.build(declaration(), world_factory=SlippedWorld)
        result, ok = "no error", False
    except DriverError as error:
        result, ok = f"DriverError: {str(error)[:150]}", "stage differs" in str(error)
    say("3. a stage that differs from the scene by 1 cm",
        "refused: DriverError 'the Isaac stage differs from the scene ...' after the line FAILED isaac start", result, ok)


def case_no_isaac_installed():
    try:
        isaac_driver.build(declaration())  # no world_factory: the real IsaacWorld
        result, ok = "no error", False
    except ModuleNotFoundError as error:
        result, ok = f"ModuleNotFoundError: {error}", "isaaclab" in str(error)
    say("4. the real world, in an env without Isaac Lab",
        "ModuleNotFoundError for isaaclab, after FAILED isaac start (exit_code 1); nothing starts", result, ok)


def case_no_depth():
    driver = isaac_driver.build(declaration(), world_factory=FakeWorld)
    try:
        driver.rgbd("head_cam")
        result, ok = "a shot was returned", False
    except RgbdUnsupported as error:
        result, ok = f"RgbdUnsupported: {error}", "isaac" in str(error)
    say("5. a colour + depth shot on the Isaac driver",
        "RgbdUnsupported 'RGB-D (depth) is not supported by the isaac backend' (the service answers 501)", result, ok)
    driver.close()


def main():
    folder = tempfile.mkdtemp(prefix="isaac_path_demo_")
    case_what_it_builds(folder)
    case_scene_choice()
    case_stage_differs()
    case_no_isaac_installed()
    case_no_depth()


if __name__ == "__main__":
    main()
