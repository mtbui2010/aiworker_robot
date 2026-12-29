"""The SG2 (ffw_sg2) is the default robot of this repo; the BG2 stays selectable with ROBOT=ffw_bg2 (job D1)."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))  # helpers next to the tests, also under `-m unittest tests.<module>`
from body_needed import needs_body  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from aiworker_robot import site  # noqa: E402
from aiworker_robot.skills import _robot_data  # noqa: E402


def make(*args):
    """A dry run of make in the repo (DOCKER=echo: no docker); the real profile/ folder is read."""
    cmd = ["make", "--no-print-directory", "DOCKER=echo", *args]
    env = {k: v for k, v in os.environ.items() if k not in ("MAKELEVEL", "MAKEFLAGS", "MFLAGS", "ROBOT", "SIM")}
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, env=env)


@needs_body
class MakeDefault(unittest.TestCase):
    def test_a_bare_run_gives_the_scene_script_the_sg2(self):
        out = make("-n", "run", "SIM=mujoco").stdout
        self.assertIn("-e ROBOT=ffw_sg2", out)
        self.assertNotIn("-e ROBOT=ffw_bg2", out)

    def test_robot_ffw_bg2_still_gives_the_bg2(self):
        out = make("-n", "run", "SIM=mujoco", "ROBOT=ffw_bg2").stdout
        self.assertIn("-e ROBOT=ffw_bg2", out)
        self.assertNotIn("-e ROBOT=ffw_sg2", out)

    def test_the_ports_are_the_same_for_both_robots(self):
        for robot in ("ffw_sg2", "ffw_bg2"):  # one slot: the two never run together
            out = make("-n", "run", "SIM=mujoco", "ROBOT=" + robot).stdout
            self.assertIn("PORT=21021", out, robot)
            self.assertIn("SCENE_PORT=22021", out, robot)

    def test_the_default_run_is_not_refused_as_a_skeleton(self):
        out = make("-n", "run", "SIM=mujoco").stdout
        self.assertIn("robot_body.unified.declaration", out)  # the check runs ...
        declared = subprocess.run(
            [sys.executable, "-m", "robot_body.unified.declaration", "robot.yaml", "--robot", "ffw_sg2", "--backend", "mujoco"],
            cwd=ROOT, capture_output=True, text=True, env=dict(os.environ))  # the suite's PYTHONPATH holds robot_body
        self.assertTrue(declared.stdout.startswith("ok"), declared.stdout + declared.stderr)  # ... and passes for the SG2

    def test_isaac_keeps_the_bg2_when_no_robot_is_named(self):
        out = make("-n", "run", "SIM=issac", "ROS_DISTRO=jazzy").stdout
        self.assertIn("-e ROBOT=ffw_bg2", out)  # the Isaac driver is the BG2's

    def test_help_says_which_robot_is_the_default(self):
        out = make("help").stdout
        self.assertIn("ROBOT=ffw_sg2", out)
        self.assertIn("ffw_bg2", out)


class OtherDefaults(unittest.TestCase):
    def test_robot_yaml_defaults_to_the_sg2(self):
        self.assertEqual(site.default_variant(), "ffw_sg2")

    def test_the_site_follows_the_default_robot(self):
        self.assertEqual(site.site_name({}), site.SG2_SIM_SITE)
        self.assertEqual(site.site_name({"ROBOT": "ffw_bg2"}), site.SITE)

    def test_the_skills_read_the_sg2_profile_unless_told_otherwise(self):
        with mock.patch.dict(os.environ, clear=False):
            os.environ.pop(_robot_data.PROFILE_ENV, None)
            self.assertEqual(_robot_data.profile_name(), "ffw_sg2")
            os.environ[_robot_data.PROFILE_ENV] = "ffw_bg2"
            self.assertEqual(_robot_data.profile_name(), "ffw_bg2")

    def test_the_scene_script_defaults_to_the_sg2_and_gives_the_api_the_matching_profile(self):
        script = (ROOT / "sim" / "scripts" / "run_scene.sh").read_text()
        self.assertIn("ROBOT=${ROBOT:-ffw_sg2}", script)
        api = script.split("start_api() {", 1)[1].split("\n}\n", 1)[0]
        self.assertIn("AIWORKER_PROFILE=$ROBOT", api)  # the BG2 asks for its own profile now: it is no longer the fallback

    def test_the_declaration_of_the_sg2_is_supported_and_the_others_stay_skeletons(self):
        import yaml
        status = {name: yaml.safe_load((ROOT / "variants" / (name + ".yaml")).read_text())["status"]
                  for name in ("ffw_sg2", "ffw_bg2", "ffw_sg2_pi05", "ffw_sh5")}
        self.assertEqual(status, {"ffw_sg2": "supported", "ffw_bg2": "supported", "ffw_sg2_pi05": "skeleton", "ffw_sh5": "skeleton"})


if __name__ == "__main__":
    unittest.main()
