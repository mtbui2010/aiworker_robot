"""`make run|status|logs` without SIM = the REAL robot (AI Worker FFW-SG2, ROS 2 Jazzy, rmw_zenoh_cpp).

Dry runs only (`make -n`, DOCKER=echo): no docker, no port, no robot is ever touched. The scripts are checked as text."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import sys as _sys
_sys.path.insert(0, str(Path(__file__).parent))  # the helper next to the tests, also under `-m unittest tests.<module>`
from body_needed import body_folder, needs_body  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CONFIGS = ROOT / "aiworker_robot" / "configs" / "common"
ROS_DIR = ROOT / "sim" / "docker" / "ros"
ZENOH_ENDPOINT = "tcp/192.168.6.2:7447"  # the robot's Zenoh router (ROBOTIS docs: External ROS 2 Communication)


def make(*args: str, extra_env: dict = None, drop: tuple = ()) -> subprocess.CompletedProcess:
    """Dry run with DOCKER=echo; the variables of an outer `make test` are dropped so this is a top-level make."""
    dropped = ("MAKELEVEL", "MAKEFLAGS", "MFLAGS", "ROS_DISTRO", "SIM", "PORT", *drop)
    env = {k: v for k, v in os.environ.items() if k not in dropped}
    env.update(extra_env or {})
    body = body_folder()
    words = ["DOCKER=echo"] + ([f"ROBOT_BODY_DIR={body}"] if body else [])
    return subprocess.run(["make", "--no-print-directory", "-n", *words, *args], cwd=ROOT,
                          capture_output=True, text=True, env=env)


@needs_body  # the run|status|logs dispatch is robot_body's mk/robot.mk
class RealRunHooks(unittest.TestCase):
    def test_run_without_sim_is_the_real_robot_in_the_jazzy_container(self):
        result = make("run")
        self.assertEqual(result.returncode, 0, result.stderr)
        out = result.stdout
        self.assertIn("aiworker_jazzy", out)  # the AI Worker is ROS 2 Jazzy
        self.assertIn("run_real.sh", out)
        self.assertNotIn("run_scene.sh", out)  # no simulator
        self.assertNotIn("fetch_models", out)
        self.assertNotIn("ensure-", out)  # nothing is installed or built by `make run` of the real robot

    def test_run_stops_what_is_ours_then_starts_and_the_ports_are_the_contract_ones(self):
        out = make("run").stdout
        self.assertLess(out.index("run_real.sh stop"), out.index("run_real.sh start"))
        self.assertIn("PORT=21020", out)  # the real robot's API port (robot_body ports)
        self.assertIn("SERVICE_PORT=22020", out)  # the real motion service, loopback in the container
        self.assertNotIn("22021", out)
        self.assertNotIn("22021", out)

    def test_the_robot_environment_is_zenoh_domain_30_and_the_robot_router(self):
        out = make("run").stdout
        self.assertIn("RMW_IMPLEMENTATION=rmw_zenoh_cpp", out)
        self.assertIn("ROS_DOMAIN_ID=30", out)
        self.assertIn(ZENOH_ENDPOINT, out)
        self.assertIn("AIWORKER_PROFILE=ffw_sg2", out)
        self.assertNotIn("rmw_fastrtps_cpp", out)

    def test_a_given_endpoint_domain_or_profile_wins(self):
        out = make("run", "REAL_ZENOH_ENDPOINT=tcp/10.0.0.9:7447", "REAL_DOMAIN_ID=31", "REAL_PROFILE=ffw_other").stdout
        self.assertIn("tcp/10.0.0.9:7447", out)
        self.assertNotIn(ZENOH_ENDPOINT, out)
        self.assertIn("ROS_DOMAIN_ID=31", out)
        self.assertIn("AIWORKER_PROFILE=ffw_other", out)

    def test_the_container_must_be_running_and_nothing_is_installed_to_start(self):
        out = make("run").stdout
        self.assertIn("container inspect", out)  # the guard of the shared mk/sim_guard.mk
        self.assertIn("not running", out)  # the line that says what to do instead of installing

    def test_status_and_logs_call_the_script_and_do_not_stop_anything(self):
        for goal in ("status", "logs"):
            with self.subTest(goal=goal):
                result = make(goal)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(f"run_real.sh {goal}", result.stdout)
                self.assertNotIn("run_real.sh stop", result.stdout)
                self.assertNotIn("run_real.sh start", result.stdout)

    def test_run_never_names_a_motion_or_arm_command(self):
        out = make("run").stdout
        for word in ("/arm", "/disarm", "robot_arm", "follow_joint_trajectory"):  # starting the service never arms it
            self.assertNotIn(word, out)

    def test_the_sim_dry_runs_do_not_get_the_real_environment(self):
        for args in (("run", "SIM=mujoco"), ("run", "SIM=mujoco", "ROS_DISTRO=jazzy")):
            out = make(*args).stdout
            self.assertNotIn("rmw_zenoh_cpp", out)
            self.assertNotIn(ZENOH_ENDPOINT, out)
            self.assertNotIn("run_real.sh", out)

    def test_the_verdict_card_says_RUNNING_aiworker_real_with_the_api_and_the_service(self):
        with tempfile.TemporaryDirectory() as folder:
            spec = Path(folder) / "spec"
            # robot_body's tool names the file; the Makefile writes it. http mode: the one with a service port to check
            make("run", extra_env={"ROBOT_RUN_SPEC": str(spec), "AIWORKER_MOTION": "http"})
            lines = spec.read_text().splitlines()
        self.assertIn("robot=aiworker", lines)
        self.assertIn("mode=real", lines)
        self.assertIn("api=http://127.0.0.1:21020", lines)
        self.assertIn("check=http http://127.0.0.1:21020/skills", lines)
        self.assertIn("also=scene http://127.0.0.1:22020", lines)
        self.assertIn("check=http http://127.0.0.1:22020/health", lines)
        self.assertTrue(any(line.startswith("stop=") and "21020" in line for line in lines), lines)  # how to stop it
        self.assertTrue(any(line.startswith("log=") for line in lines), lines)


class RealRunFiles(unittest.TestCase):
    """What is declared as data and what the container script does, read as text (nothing runs)."""

    def setUp(self):
        self.script = (ROOT / "sim" / "scripts" / "run_real.sh").read_text()

    def test_jazzy_release_file_declares_the_real_values_with_their_source(self):
        text = (ROS_DIR / "jazzy.env").read_text()
        for line in ("REAL_RMW_IMPLEMENTATION=rmw_zenoh_cpp", "REAL_DOMAIN_ID=30", f"REAL_ZENOH_ENDPOINT={ZENOH_ENDPOINT}"):
            self.assertIn(line, text.splitlines())
        self.assertIn("docs.robotis.com/docs/systems/aiworker/quick_start_guide/in_depth_guide/external_ros2_communication", text)
        self.assertIn("rmw_fastrtps_cpp", text)  # the sim keeps its own middleware: nothing existing changes
        self.assertIn("RUN_DOMAIN_ID=52", text.splitlines())

    def test_the_humble_release_file_has_no_real_robot_values(self):
        self.assertNotIn("REAL_", (ROS_DIR / "humble.env").read_text())

    def test_the_zenoh_client_override_is_the_documented_one(self):
        for part in ("transport/shared_memory/enabled=true", 'mode=\\"client\\"', "connect/endpoints=", "ZENOH_CONFIG_OVERRIDE"):
            self.assertIn(part, self.script)

    def test_jazzy_installs_the_zenoh_rmw_and_humble_does_not(self):
        self.assertIn("ros-jazzy-rmw-zenoh-cpp", (ROS_DIR / "jazzy.apt").read_text().split())
        self.assertNotIn("zenoh", (ROS_DIR / "humble.apt").read_text())

    def test_the_script_starts_the_service_and_the_api_with_the_pid_file_life_of_robot_body(self):
        for part in ("-m aiworker_robot.real", "--host 127.0.0.1", "--port \"$SERVICE_PORT\"", "aiworker_robot.serve",
                     "AIWORKER_SCENE_URL=\"http://127.0.0.1:$SERVICE_PORT\"", "AIWORKER_PROFILE", "sim_proc.sh",
                     "start_one", "stop_one", "run_verb"):
            self.assertIn(part, self.script)

    def test_the_script_never_sends_a_command_to_the_robot(self):
        for word in ("/arm", "/disarm", "/move", "/command", "ros2 topic pub", "ros2 action send_goal"):
            self.assertNotIn(word, self.script)

    def test_the_sim_bar_of_the_simulator_is_switched_off_for_the_real_robot(self):
        self.assertIn("AIWORKER_SIM_BAR=off", self.script)  # no Sim bar (reset, spawn) on a real robot

    def test_the_robot_is_never_ssh_ed_to_by_make_or_script(self):
        text = (ROOT / "mk" / "real.mk").read_text() + self.script
        self.assertNotIn("ssh ", text)


class RealButtons(unittest.TestCase):
    """The dashboard of the real robot: the default buttons of the sim plus a `safety` group; the sim's own file stays as it is."""

    def load(self, name):
        return json.loads((CONFIGS / name).read_text())

    def test_the_real_button_files_are_valid_and_every_group_exists(self):
        buttons, groups = self.load("buttons.json"), self.load("button_groups.json")
        self.assertEqual(len({b["id"] for b in buttons}), len(buttons))
        self.assertEqual({b["group"] for b in buttons}, {g["id"] for g in groups})

    def test_the_safety_buttons_are_in_ready_with_the_one_at_a_time_warning(self):
        buttons = [b for b in self.load("buttons.json") if b["id"].startswith("safety_")]
        self.assertEqual({b["group"] for b in buttons}, {"ready"})  # no group of their own: they sit in Ready
        plans = {b["plan"] for b in buttons}
        self.assertEqual(plans, {'robot_arm::by="operator"', "robot_disarm::", "robot_stop::", "robot_safety::"})  # Arm is the operator's skill
        self.assertNotIn("safety", {g["id"] for g in self.load("button_groups.json")})
        group = next(g for g in self.load("button_groups.json") if g["id"] == "ready")
        text = group["name"].lower()
        self.assertIn("physical ai manager", text)  # visible: the group name is what the dashboard shows
        self.assertIn("one at a time", text)

    def test_the_ready_group_comes_first_with_the_safety_buttons_first_in_it_and_no_scene_task_is_offered(self):
        groups = [g["id"] for g in self.load("button_groups.json")]
        self.assertEqual(groups[0], "ready")
        ready = [b["id"] for b in self.load("buttons.json") if b["group"] == "ready"]
        self.assertEqual(ready[:4], ["safety_disarm", "safety_stop", "safety_status", "safety_arm"])  # STOP stays at the front of the row
        plans = " ".join(b["plan"] for b in self.load("buttons.json"))
        for scene_skill in ("find::", "pick::", "place::"):  # the real service has no scene (contract: not in scope)
            self.assertNotIn(scene_skill, plans)

    NOT_ON_THE_SG2 = set()  # init, pick ready, the four grip buttons are back: the SG2 profile has the poses and the finger angles (job B1)

    def test_the_motion_buttons_of_the_sim_are_all_there(self):
        real = {b["id"] for b in self.load("buttons.json")}  # ids, not plans: the plans may be sized to the SG2's step clip
        sim = {b["id"] for b in self.load("buttons.json") if b["group"] != "task"}
        self.assertEqual(sim - real, self.NOT_ON_THE_SG2)  # nothing is missing: the skills split a long move into clipped steps

    def test_the_sim_buttons_do_not_get_the_safety_group(self):
        self.assertNotIn("safety", {b["group"] for b in self.load("buttons.json")})

    def test_a_run_folder_of_the_real_robot_gets_the_real_buttons_and_the_sim_one_the_sim_buttons(self):
        from aiworker_robot import site
        for real, buttons, groups in ((True, "buttons.json", "button_groups.json"),
                                      (False, "buttons.json", "button_groups.json")):
            env = {"AIWORKER_REAL_ROBOT": "1"} if real else {"AIWORKER_PROFILE": "ffw_sg2", "ROBOT": "ffw_bg2"}  # the profile alone never means real; D1: the BG2 sim is named
            with tempfile.TemporaryDirectory() as run_dir:
                common = site.write_site(run_dir, kind="http", env=env) / "common"
                self.assertEqual(json.loads((common / "buttons.json").read_text()), self.load(buttons))
                self.assertEqual(json.loads((common / "button_groups.json").read_text()), self.load(groups))

    def test_real_buttons_edited_on_the_dashboard_are_kept(self):
        from aiworker_robot import site
        with tempfile.TemporaryDirectory() as run_dir:
            common = site.write_site(run_dir, kind="http", env={"AIWORKER_REAL_ROBOT": "1"}) / "common"
            (common / "buttons.json").write_text("[]")
            site.write_site(run_dir, kind="http", env={"AIWORKER_REAL_ROBOT": "1"})
            self.assertEqual((common / "buttons.json").read_text(), "[]")

    def test_the_script_marks_its_api_as_the_real_robot(self):
        self.assertIn("AIWORKER_REAL_ROBOT=1", (ROOT / "sim" / "scripts" / "run_real.sh").read_text())


if __name__ == "__main__":
    unittest.main()
