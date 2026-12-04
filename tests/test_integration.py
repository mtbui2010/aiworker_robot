"""The parts built apart fit together: Makefile + profile + sim scripts + Isaac make file (dry runs, no docker)."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import subprocess
import unittest
from pathlib import Path


import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).parent))  # the helper next to the tests, also under `-m unittest tests.<module>`
from body_needed import needs_body  # noqa: E402
ROOT = Path(__file__).resolve().parents[1]


def make_dry(*args: str) -> subprocess.CompletedProcess:
    """`make -n <args>` with DOCKER=echo, so every docker call is only printed."""
    return subprocess.run(["make", "-n", "DOCKER=echo", *args], cwd=ROOT, capture_output=True, text=True)


@needs_body  # the Makefile / door needs robot_body: one clear skip, a failure under REQUIRE_ROBOT_BODY=1
class MujocoRun(unittest.TestCase):
    def test_default_robot_has_a_real_profile(self):
        result = make_dry("run", "SIM=mujoco", "ROS_DISTRO=humble")          # ROBOT=ffw_bg2 must exist in profile/
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_robot_without_a_profile_is_refused(self):
        result = make_dry("run", "SIM=mujoco", "ROS_DISTRO=humble", "ROBOT=ffw_nope")
        self.assertNotEqual(result.returncode, 0)

    def test_run_calls_a_script_that_exists(self):
        out = make_dry("run", "SIM=mujoco", "ROS_DISTRO=jazzy").stdout
        self.assertIn("scripts/run_scene.sh", out)
        self.assertTrue((ROOT / "sim" / "scripts" / "run_scene.sh").is_file())

    def test_make_run_names_scripts_and_a_launcher_that_exist(self):
        out = make_dry("run", "SIM=mujoco", "ROS_DISTRO=humble").stdout
        self.assertIn("scripts/aiworker_container.sh", out)
        container = (ROOT / "sim" / "scripts" / "aiworker_container.sh").read_text()
        for script in ("setup_api.sh", "setup_mujoco.sh", "install_pkgs.sh"):  # the container script runs them inside the container
            self.assertTrue((ROOT / "sim" / "scripts" / script).is_file(), script)
        self.assertIn("setup", container)
        for script in ("setup_api.sh", "setup_mujoco.sh"):  # the hooks name them (mk/container.mk)
            self.assertIn(script, (ROOT / "mk" / "container.mk").read_text())
        self.assertIn("install_pkgs.sh robot", (ROOT / "sim" / "scripts" / "setup_api.sh").read_text())  # the one pip list
        self.assertIn("install_pkgs.sh", (ROOT / "sim" / "scripts" / "setup_mujoco.sh").read_text())
        self.assertTrue((ROOT / "aiworker_robot" / "serve.py").is_file())  # run_scene.sh starts python -m aiworker_robot.serve
        self.assertIn("aiworker_robot.serve", (ROOT / "sim" / "scripts" / "run_scene.sh").read_text())

    def test_api_and_scene_ports_differ_in_every_release(self):
        for distro, api, scene in (("humble", "8211", "9011"), ("jazzy", "8211", "9012")):
            out = make_dry("run", "SIM=mujoco", f"ROS_DISTRO={distro}").stdout
            self.assertIn(f"PORT={api}", out)
            self.assertIn(f"SCENE_PORT={scene}", out)

    def test_every_scene_the_make_file_may_run_exists(self):
        for scene in ("workbench_pick_place", "shelf_to_cart_box", "bin_sorting"):
            self.assertTrue((ROOT / "sim" / "scenes" / f"{scene}.xml").is_file(), scene)

    def test_robot_profile_names_a_model_the_sim_knows(self):
        models = (ROOT / "sim" / "models.yaml").read_text()
        self.assertIn("ffw_bg2", models)


@needs_body  # the Makefile / door needs robot_body: one clear skip, a failure under REQUIRE_ROBOT_BODY=1
class IsaacRun(unittest.TestCase):
    def test_isaac_commands_name_the_container_of_the_ros_release(self):
        out = make_dry("check", "SIM=issac", "ROS_DISTRO=jazzy", "ISSAC_SPEC=placeholder", "ISSAC_URDF=/sim/x.urdf").stdout
        self.assertIn("aiworker_jazzy", out, "the Isaac commands have no container name")
        self.assertNotIn("exec  ", out, "an empty container name leaves two spaces after exec")


if __name__ == "__main__":
    unittest.main()
