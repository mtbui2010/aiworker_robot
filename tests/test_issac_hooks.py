"""mk/issac.mk on the shared run flow of robot_body: the hooks it declares and what it adds to the goals.

A tiny Makefile includes mk/issac.mk and robot_body's mk/isaac.mk; the flow's own recipes are stubs.
"""
import offline_guard  # noqa: F401  (first: the suite must not reach a running sim)
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))  # helpers next to the tests
from body_needed import body_folder  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
BODY = body_folder()
HAS_SHARED = BODY is not None and (BODY / "mk" / "isaac.mk").is_file()
STUB = """DOCKER ?= echo
SIM_CONTAINER ?= c_jazzy
ROS_DISTRO ?= jazzy
RUN_ROBOT = aiworker
IS_RUNNING = true
SIM_SETUP_mujoco = /sim/a /sim/b
include {repo}/mk/issac.mk
include {body}/mk/isaac.mk
show:
\t@printf '%s\\n' '$($(V))'
terminate-issac status-issac logs-issac:
\t@echo FLOW $@
"""
CLEAN = ("MAKELEVEL", "MAKEFLAGS", "MFLAGS", "AUTO_INSTALL", "FETCH_MODELS", "ROS_DISTRO", "SIM")


@unittest.skipUnless(HAS_SHARED, "robot_body with mk/isaac.mk not found: set ROBOT_BODY_DIR")
class Hooks(unittest.TestCase):
    def make(self, *words, flow="issac"):
        env = {k: v for k, v in os.environ.items() if k not in CLEAN and not k.startswith("ISSAC_")}
        with tempfile.TemporaryDirectory() as folder:
            stub = Path(folder) / "Makefile"
            stub.write_text(STUB.format(repo=ROOT, body=BODY))
            parent = str(ROOT.parent)  # the checkout lies under the mounted folder
            return subprocess.run(
                ["make", "--no-print-directory", "-f", str(stub), "-C", str(ROOT),
                 f"SIM_FLOW_MODES={flow}", f"AIWORKER_PARENT={parent}",
                 f"ROBOT_BODY_DIR={parent}/robot_body", f"ROBOT_AGENT_DIR={parent}/robot_agent",
                 "PORT=8212", "SCENE_PORT=9012", *words], env=env, capture_output=True, text=True)

    def value(self, name, *words):
        done = self.make("show", f"V={name}", *words)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.strip()

    def test_setup_is_the_robot_venv_then_the_shared_isaac_script(self):
        self.assertEqual(self.value("SIM_SETUP_issac"),
                         "/sim/scripts/setup_api.sh /aiworker_parent/robot_body/mk/isaac/setup_issac.sh")

    def test_the_sim_call_is_the_live_scene_script(self):
        call = self.value("SIM_CALL_issac")
        self.assertIn("BACKEND=issac", call)
        self.assertTrue(call.endswith("/sim/scripts/run_scene.sh"), call)

    def test_ports_check_and_model_download(self):
        self.assertEqual(self.value("SIM_PORTS_issac"), "9012 8212")
        self.assertEqual(self.value("SIM_CHECK_issac"), "check-issac")
        self.assertEqual(self.value("SIM_PRE_issac"), "fetch-models")
        self.assertEqual(self.value("SIM_PRE_issac", "FETCH_MODELS=0"), "")

    def test_a_folder_outside_the_mounted_parent_is_refused(self):
        done = self.make("refuse", "ROBOT_AGENT_DIR=/elsewhere/robot_agent",
                         "--eval=refuse:;@$(SIM_REFUSE_issac)")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("/elsewhere/robot_agent", done.stdout)
        self.assertIn(f"is not under {ROOT.parent}", done.stdout)

    def test_folders_under_the_mounted_parent_pass(self):
        done = self.make("refuse", "--eval=refuse:;@$(SIM_REFUSE_issac)")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_terminate_status_and_logs_also_cover_the_one_shot_view(self):
        for goal in ("terminate-issac", "status-issac", "logs-issac"):
            done = self.make("-n", goal)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertIn("issac/", done.stdout, goal)  # the view's run folder
            self.assertIn(f"FLOW {goal}", done.stdout, goal)  # and the flow's own recipe
            self.assertNotIn("overriding recipe", done.stderr)

    def test_a_run_also_stops_a_left_over_view(self):
        self.assertIn("view.pid", self.value("SIM_STOP_MORE_issac"))

    def test_the_old_recipes_are_gone_when_the_flow_serves_issac(self):
        done = self.make("-n", "run-issac")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("No rule to make target", done.stderr)

    def test_the_one_shot_check_keeps_its_recipe_on_the_shared_flow(self):
        done = self.make("-n", "check-issac")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("issac_view.py", done.stdout)


@unittest.skipUnless(HAS_SHARED, "robot_body with mk/isaac.mk not found: set ROBOT_BODY_DIR")
class RunNeverStartsTheView(unittest.TestCase):
    def test_run_calls_the_scene_script_and_never_the_view(self):
        env = {k: v for k, v in os.environ.items() if k not in CLEAN and not k.startswith("ISSAC_")}
        done = subprocess.run(
            ["make", "--no-print-directory", "-n", "run", "SIM=issac", "DOCKER=echo",
             "RUN_VERDICT=0", f"ROBOT_BODY_DIR={BODY}"],
            cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("run_scene.sh start", done.stdout)
        self.assertNotIn("issac_view.py", done.stdout)


if __name__ == "__main__":
    unittest.main()
