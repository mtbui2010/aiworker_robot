"""The Makefile picks the sim, ROS release and robot correctly and fails clearly (dry runs with DOCKER=echo: no docker)."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import subprocess
import tempfile
import unittest
from pathlib import Path


import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).parent))  # the helper next to the tests, also under `-m unittest tests.<module>`
from body_needed import needs_body  # noqa: E402
ROOT = Path(__file__).resolve().parents[1]


def make(*args: str, profile_dir: str = "") -> subprocess.CompletedProcess:
    """Run make in the repo with DOCKER=echo; PROFILE_DIR points at a folder that holds ffw_bg2.yaml."""
    cmd = ["make", "--no-print-directory", "DOCKER=echo", f"PROFILE_DIR={profile_dir or PROFILES}", *args]
    # drop the variables of an outer `make test`, so the inner make starts as a top-level make
    env = {k: v for k, v in os.environ.items() if k not in ("MAKELEVEL", "MAKEFLAGS", "MFLAGS")}
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, env=env)


@needs_body  # the Makefile / door needs robot_body: one clear skip, a failure under REQUIRE_ROBOT_BODY=1
class MakefileCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # a made-up profile folder: the real profile/ belongs to another part of the repo
        cls._tmp = tempfile.TemporaryDirectory()
        global PROFILES
        PROFILES = cls._tmp.name
        (Path(PROFILES) / "ffw_bg2.yaml").write_text("name: ffw_bg2\nports:\n  slot: 1\n")  # the Makefile reads the slot for the API port

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_help_lists_the_main_targets(self):
        out = make("help").stdout
        for target in ("install", "run", "terminate", "status", "logs", "build-mujoco", "test"):
            self.assertIn(target, out)

    def test_help_names_both_ros_domains(self):
        out = make("help").stdout
        self.assertIn("40+slot", out)  # the sim's rclpy nodes
        self.assertIn("51 humble / 52 jazzy", out)  # the container / scene domain from the ports reader

    def test_help_works_even_with_wrong_values(self):
        self.assertEqual(make("help", "ROS_DISTRO=foo").returncode, 0)  # a wrong release never blocks help
        wrong_sim = make("help", "SIM=x")  # robot_body mk/robot.mk: a wrong SIM stops any goal and lists the valid ones
        self.assertNotEqual(wrong_sim.returncode, 0)
        self.assertIn("valid: mujoco issac", wrong_sim.stderr)

    def test_default_run_is_humble_mujoco(self):
        out = make("-n", "run", "SIM=mujoco").stdout
        self.assertIn("aiworker_humble", out)
        self.assertIn("PORT=21021", out)  # mujoco sim API port (slot 1)
        self.assertIn("SCENE=workbench_pick_place", out)

    def test_jazzy_gives_its_container_and_port(self):
        out = make("-n", "run", "SIM=mujoco", "ROS_DISTRO=jazzy").stdout
        self.assertIn("aiworker_jazzy", out)
        self.assertIn("PORT=21021", out)  # the sim API port follows the mode: jazzy shares it
        self.assertIn("ROS_DOMAIN_ID=52", out)
        self.assertNotIn("aiworker_humble", out)

    def test_ros_distro_never_implies_a_sim(self):  # the implication was removed: SIM must be named (see test_run_split.py)
        self.assertNotIn("implied", make("-n", "run", "SIM=mujoco", "ROS_DISTRO=jazzy").stdout)

    def test_run_terminates_first(self):
        out = make("-n", "run", "SIM=mujoco").stdout
        self.assertIn("run_scene.sh stop", out)
        self.assertLess(out.index("run_scene.sh stop"), out.index("run_scene.sh start"))

    def test_run_makes_the_container_and_venvs_first(self):
        out = make("-n", "run", "SIM=mujoco").stdout
        self.assertIn("mk/sh/container.sh ensure-mujoco", out, "make run must make the missing container and venvs itself")
        self.assertLess(out.index("mk/sh/container.sh ensure-mujoco"), out.index("run_scene.sh start"))

    def test_auto_install_zero_skips_the_container_step(self):
        out = make("-n", "run", "SIM=mujoco", "AUTO_INSTALL=0").stdout
        self.assertIn("mk/sh/container.sh check-mujoco", out)  # it only looks
        self.assertNotIn("ensure-mujoco", out)
        self.assertNotIn("fetch_models.sh", out)
        self.assertIn("run_scene.sh start", out)

    def test_run_fetches_the_robot_model_when_missing(self):
        out = make("-n", "run", "SIM=mujoco").stdout
        self.assertIn("fetch_models.sh", out, "make run must download the missing robot model itself")
        self.assertLess(out.index("fetch_models.sh"), out.index("run_scene.sh start"))

    def test_fetch_models_zero_skips_the_download(self):
        out = make("-n", "run", "SIM=mujoco", "FETCH_MODELS=0").stdout
        self.assertNotIn("fetch_models.sh", out)
        self.assertIn("run_scene.sh start", out)

    def test_fetch_models_is_its_own_target(self):
        self.assertIn("fetch_models.sh", make("-n", "fetch-models").stdout)

    def test_missing_model_message_names_the_host_command(self):
        script = (ROOT / "sim" / "scripts" / "run_scene.sh").read_text()
        self.assertIn("make fetch-models", script)  # the container has no git/network use: the host command is the one to run

    def test_missing_container_message_names_the_install_line(self):
        # AUTO_INSTALL=0 with no container: nothing is made, and the refusal says what to type
        result = make("run", "SIM=mujoco", "AUTO_INSTALL=0", "RUN_VERDICT=0", "DOCKER=true")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("make install SIM=mujoco", result.stdout + result.stderr)

    def test_install_uses_the_release_file(self):
        out = make("-n", "install", "SIM=mujoco", "ROS_DISTRO=jazzy").stdout
        self.assertIn('IMAGE="aiworker:jazzy"', out)
        self.assertIn('RUN_DOMAIN_ID="52"', out)

    def test_unknown_ros_distro_is_reported(self):
        result = make("-n", "run", "SIM=mujoco", "ROS_DISTRO=foo")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unknown ROS_DISTRO=foo", result.stderr)
        self.assertIn("humble", result.stderr)

    def test_unknown_sim_is_reported(self):
        result = make("-n", "run", "SIM=x")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unknown SIM=x", result.stderr)

    def test_unknown_robot_is_reported(self):
        result = make("-n", "run", "SIM=mujoco", "ROBOT=nobody")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unknown ROBOT=nobody", result.stderr)

    def test_issac_without_its_file_says_not_available(self):
        result = make("check", "SIM=issac", "ISSAC_MK=mk/does_not_exist.mk")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("SIM=issac not available", result.stdout + result.stderr)

    def test_misspelled_isaac_hints_the_right_name(self):
        self.assertIn("issac", make("-n", "run", "SIM=isaac").stderr)

    def test_run_gives_the_scene_server_its_own_port(self):
        self.assertIn("SCENE_PORT=22021", make("-n", "run", "SIM=mujoco").stdout)
        self.assertIn("SCENE_PORT=22021", make("-n", "run", "SIM=mujoco", "ROS_DISTRO=jazzy").stdout)

    def test_sim_api_port_follows_the_mode_and_port_override_wins(self):
        self.assertIn("PORT=21022", make("-n", "check", "SIM=issac", "ISSAC_SPEC=x").stdout)  # issac sim API port
        self.assertIn("PORT=21022", make("-n", "check", "SIM=issac", "ISSAC_SPEC=x", "ROS_DISTRO=jazzy").stdout)
        self.assertIn("PORT=9999", make("-n", "run", "SIM=mujoco", "PORT=9999").stdout)  # the command line wins
        self.assertNotIn("PORT=21021", make("-n", "run", "SIM=mujoco", "PORT=9999").stdout)

    def test_real_run_refusal_names_the_real_port_21020(self):
        # changed 2026-12-08 (owner): no SIM is wired to the real-robot hooks (mk/real.mk); it names port 21020 and refuses a release that is not jazzy
        for goal in ("run", "status", "logs"):  # terminate is by PORT, no real-robot hook
            result = make("-n", goal)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("run_real.sh", result.stdout, goal)
            self.assertIn("PORT=21020", result.stdout, goal)
            refused = make("-n", goal, "ROS_DISTRO=humble")
            self.assertNotEqual(refused.returncode, 0)
            self.assertIn("jazzy", refused.stderr, goal)
        self.assertIn("21020", make("help").stdout)  # help also says where the real robot is

    def test_status_and_logs_without_sim_are_wired_to_the_real_robot_and_start_nothing(self):
        # changed 2026-12-08 (owner): they used to be refused like on the other robots
        for goal in ("status", "logs"):
            dry = make("-n", goal)
            self.assertEqual((dry.returncode, dry.stderr), (0, ""), dry.stderr)
            self.assertIn(f"run_real.sh {goal}", dry.stdout)
            self.assertNotIn("run_real.sh start", dry.stdout)
            self.assertNotIn("run_scene.sh", dry.stdout)  # not the simulator
            result = make(goal)  # DOCKER=echo: the container is "not running", so no action reaches it
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("is not running", result.stdout)
            self.assertNotIn("run_real.sh", result.stdout)

    def test_real_run_with_the_container_not_running_stops_before_any_docker_action(self):
        result = make("run", "RUN_VERDICT=0")  # DOCKER=echo: the container never reads as running
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("is not running", result.stdout + result.stderr)
        self.assertNotIn("run_real.sh", result.stdout + result.stderr)  # no stop, no start

    def test_ci_is_the_tests_with_robot_body_required(self):
        out = make("-n", "ci").stdout
        self.assertIn("REQUIRE_ROBOT_BODY=1", out)
        self.assertIn("unittest discover -s tests", out)

    def test_plain_install_is_the_container_with_the_robot_venv_and_never_names_a_sim(self):
        out = make("-n", "install").stdout
        self.assertRegex(out, r"mk/sh/container\.sh install\n")
        self.assertIn('SIM_CONTAINER="aiworker_humble"', out)
        for word in ("SIM_SETUP_", "install-"):
            self.assertNotIn(word, out, "plain install must not set up a sim")
        self.assertNotIn("-m venv", out)  # no host venv any more

    def test_install_sim_mujoco_makes_only_the_mujoco_venv_step(self):
        out = make("-n", "install", "SIM=mujoco").stdout
        self.assertIn("mk/sh/container.sh install-mujoco", out)
        self.assertNotIn("install-issac", out)
        self.assertNotIn("/venv/", out)  # no venv path or mount is spelled in the make line: the script owns it, inside the container

    def test_install_sim_issac_passes_the_spec_and_refuses_an_unknown_sim(self):
        out = make("-n", "install", "SIM=issac", "ISSAC_SPEC=pkg==1").stdout
        self.assertIn('ISSAC_SPEC="pkg==1"', out)
        self.assertIn("mk/sh/container.sh install-issac", out)
        bad = make("-n", "install", "SIM=x")
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("valid: mujoco issac", bad.stderr)

    def test_install_ports_and_scene_ports_are_unchanged(self):
        self.assertIn("PORT=21021", make("-n", "run", "SIM=mujoco").stdout)
        self.assertIn("PORT=21022", make("-n", "check", "SIM=issac", "ISSAC_SPEC=x").stdout)
        self.assertIn("SCENE_PORT=22021", make("-n", "run", "SIM=mujoco", "ROS_DISTRO=jazzy").stdout)

    def test_the_old_container_family_is_gone_from_the_make_files(self):
        out = make("-n", "run", "SIM=mujoco").stdout + make("-n", "install", "SIM=mujoco").stdout
        self.assertNotIn("aiworker_sim_", out)
        self.assertNotIn("aiworker-sim", out)
        self.assertNotIn("Dockerfile.sim", out)


PROFILES = ""

if __name__ == "__main__":
    unittest.main()
