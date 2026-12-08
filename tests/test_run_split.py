"""`make run|status|logs` without SIM mean the REAL robot (no launcher yet: refuse); the sim needs SIM=... or `make sim*`. `terminate` is by PORT."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import subprocess
import unittest
from pathlib import Path

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).parent))  # the helper next to the tests, also under `-m unittest tests.<module>`
from body_needed import body_folder, needs_body  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "tests" / "data" / "run_sim_dryrun.txt"  # `make -n run SIM=...` recorded before the split
NO_LAUNCHER = "real robot: no launcher wired yet (needs robot_body HardwareBackend transport); use SIM=<mujoco|issac> or make sim"  # wording of robot_body mk/robot.mk
RECORDED_PARENT = "/media/cwroh-b/ws/workdir"  # checkout parent on the machine where the golden was recorded
BODY_TOKEN = "<ROBOT_BODY>"  # where robot_body is (ROBOT_BODY_DIR differs per machine and worktree)
PARENT_TOKEN = "<PARENT>"  # placeholder compared on both sides, so the test passes in any location
REPO_TOKEN = "<REPO>"  # this checkout's folder, whatever a worktree calls it
KEY_TOKEN = "<CHECKOUT_KEY>"  # the checkout's path with "_" for "/": names its Isaac run folder
CONTAINER_PARENT = "/workdir"  # where the container mounts the folder that holds the checkouts
CHECKOUT_TOKEN = CONTAINER_PARENT + "/<CHECKOUT>"  # this checkout as the container sees it, whatever its folder is called
BODY_CHECKOUT_TOKEN = CONTAINER_PARENT + "/<BODY_CHECKOUT>"  # robot_body as the container sees it
SIM_CASES =[["run", "SIM=mujoco"], ["run", "SIM=mujoco", "ROS_DISTRO=jazzy"], ["run", "SIM=issac"], ["run", "SIM=issac", "ROS_DISTRO=jazzy"],
            ["check", "SIM=issac"], ["check", "SIM=issac", "ROS_DISTRO=jazzy"]]


def make(*args: str, drop: tuple = ()) -> subprocess.CompletedProcess:
    """Dry run with DOCKER=echo; the variables of an outer `make test` are dropped so this is a top-level make."""
    env = {k: v for k, v in os.environ.items() if k not in ("MAKELEVEL", "MAKEFLAGS", "MFLAGS", *drop)}
    return subprocess.run(["make", "--no-print-directory", "-n", "DOCKER=echo", *args], cwd=ROOT, capture_output=True, text=True, env=env)


def main_checkout() -> Path:
    """The repo's main checkout (a worktree's git folder lies in it)."""
    done = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                          capture_output=True, text=True)
    return Path(done.stdout.strip()).parent


def sim_dry_runs() -> str:
    """The dry runs of SIM_CASES with every machine-dependent path replaced: what the golden file holds."""
    # robot_agent and robot_body are pinned; the caller's PYTHONPATH (the recipes show it) and ROS_DISTRO (an outer
    # `make ci` exports its own, which would win over SIM=issac's jazzy) are dropped
    pins = (f"ROBOT_AGENT_DIR={ROOT.parent / 'robot_agent'}", f"ROBOT_BODY_DIR={body_folder()}")
    blocks = []
    for args in SIM_CASES:
        r = make(*args, *pins, drop=("PYTHONPATH", "ROS_DISTRO"))
        blocks.append(f"### {' '.join(args)}\n{r.stdout}{r.stderr}")
    text = "".join(blocks).replace(str(ROOT).replace("/", "_"), KEY_TOKEN)  # this checkout's own run folder
    text = text.replace(str(body_folder()), BODY_TOKEN).replace(str(ROOT), REPO_TOKEN)  # robot_body and this checkout
    text = text.replace(str(main_checkout()), REPO_TOKEN)  # the folder the container mounts writable
    text = text.replace(str(ROOT.parent), PARENT_TOKEN)  # normalise this checkout's parent
    text = text.replace(f"{CONTAINER_PARENT}/{ROOT.name}", CHECKOUT_TOKEN)  # folder names differ per worktree
    text = text.replace(f"{CONTAINER_PARENT}/{main_checkout().name}", CHECKOUT_TOKEN)
    return same_body_name(text.replace(f"{CONTAINER_PARENT}/{Path(body_folder()).name}", BODY_CHECKOUT_TOKEN))


def same_body_name(text: str) -> str:
    """The plain name robot_body and the tested checkout are one thing: from main they are the same folder."""
    return text.replace(f"{CONTAINER_PARENT}/robot_body", BODY_CHECKOUT_TOKEN)


@needs_body  # the refusal text comes from robot_body's mk/robot.mk
class RealRobotRefusal(unittest.TestCase):
    """No SIM: stop with the message before any recipe (so before docker or a port) and exit non-zero."""

    # changed 2026-12-08 (owner): no SIM is the real robot's hooks of mk/real.mk (REAL_RUN / REAL_STATUS / REAL_LOGS), no longer refused
    def test_each_run_type_goal_refuses_without_sim(self):
        for goal in ("run", "status", "logs"):  # terminate is by PORT now (test_terminate_port.py)
            with self.subTest(goal=goal):
                result = make(goal, drop=("ROS_DISTRO",))
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertNotIn(NO_LAUNCHER, result.stderr)  # wired: no refusal any more
                self.assertIn(f"run_real.sh {goal}" if goal != "run" else "run_real.sh start", result.stdout)
                self.assertNotIn("run_scene.sh", result.stdout)  # the real robot, not a simulator
                refused = make(goal, "ROS_DISTRO=humble")  # the AI Worker is jazzy: any other release stops before a recipe
                self.assertNotEqual(refused.returncode, 0)
                self.assertIn("jazzy", refused.stderr)
                self.assertEqual(refused.stdout, "")  # nothing would be executed: no docker, no kill, no port

    def test_ros_distro_alone_no_longer_starts_a_sim(self):
        result = make("run", "ROS_DISTRO=jazzy")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(NO_LAUNCHER, result.stderr)
        self.assertIn("aiworker_jazzy", result.stdout)  # the real robot's container
        self.assertIn("run_real.sh", result.stdout)
        self.assertNotIn("run_scene.sh", result.stdout)  # still no sim implied by the release
        self.assertNotIn("implied", result.stdout + result.stderr)

    def test_help_and_test_goals_do_not_need_sim(self):
        self.assertNotIn(NO_LAUNCHER, make("help").stderr)
        self.assertNotIn(NO_LAUNCHER, make("install").stderr)


@needs_body  # the sim targets include robot_body's guard fragment
class SimUnchanged(unittest.TestCase):
    def test_explicit_sim_dry_runs_equal_the_recorded_ones(self):
        recorded = GOLDEN.read_text().replace(RECORDED_PARENT, PARENT_TOKEN)  # normalise the recorded parent
        self.assertEqual(sim_dry_runs(), same_body_name(recorded))

    def test_make_sim_equals_run_with_sim_mujoco(self):
        for sim_goal, goal in (("sim", "run"), ("sim-status", "status"), ("sim-logs", "logs")):  # sim-terminate: see test_terminate_port.py
            with self.subTest(goal=sim_goal):
                expected = make(goal, "SIM=mujoco")
                got = make(sim_goal)
                self.assertEqual(got.returncode, 0)
                self.assertEqual((got.stdout, got.stderr), (expected.stdout, expected.stderr))

    def test_make_sim_takes_a_release(self):
        self.assertEqual(make("sim", "ROS_DISTRO=jazzy").stdout, make("run", "SIM=mujoco", "ROS_DISTRO=jazzy").stdout)

    def test_bad_sim_lists_the_valid_modes(self):
        result = make("run", "SIM=x")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unknown SIM=x: valid: mujoco issac", result.stderr)  # wording of robot_body mk/robot.mk

    def test_terminate_issac_is_harmless_when_the_container_is_not_there(self):
        env = {k: v for k, v in os.environ.items() if k not in ("MAKELEVEL", "MAKEFLAGS", "MFLAGS")}
        # docker answers, there is no container: "nothing runs" must not be an error
        result = subprocess.run(["make", "--no-print-directory", "terminate-issac", "SIM=issac", "DOCKER=sh tests/docker_without_container.sh"], cwd=ROOT, capture_output=True, text=True, env=env)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_make_sim_can_still_name_issac(self):
        self.assertEqual(make("sim", "SIM=issac").stdout, make("run", "SIM=issac").stdout)


if __name__ == "__main__":
    unittest.main()
