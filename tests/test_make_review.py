"""One container name, one Isaac pip list, sizes said first, refusals before downloads (no docker)."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))  # helpers next to the tests
from body_needed import body_folder, needs_body  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CLEAN = ("MAKELEVEL", "MAKEFLAGS", "MFLAGS", "AUTO_INSTALL", "ROS_DISTRO", "SIM", "SIM_CONTAINER",
         "AIWORKER_SIM_CONTAINER", "ROBOT_BODY_DIR")


def make(*words, body=None):
    """The real Makefile; docker is only echoed."""
    env = {k: v for k, v in os.environ.items() if k not in CLEAN}
    return subprocess.run(
        ["make", "--no-print-directory", "DOCKER=echo", "RUN_VERDICT=0",
         f"ROBOT_BODY_DIR={body or body_folder()}", *words],
        cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)


@needs_body
class OneContainerName(unittest.TestCase):
    def test_sim_container_names_the_container_of_every_step(self):
        for goal in (("terminate-mujoco",), ("status", "SIM=mujoco"), ("run", "SIM=mujoco"),
                     ("run", "SIM=issac"), ("install", "SIM=mujoco")):
            done = make("-n", *goal, "SIM_CONTAINER=fw_x")
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertIn("fw_x", done.stdout, goal)
            self.assertNotRegex(done.stdout, r"aiworker_(humble|jazzy)\b(?![_/])", goal)

    def test_the_older_name_still_works(self):
        done = make("-n", "run", "SIM=mujoco", "AIWORKER_SIM_CONTAINER=fw_old")
        self.assertIn('SIM_CONTAINER="fw_old"', done.stdout)
        self.assertNotIn('AIWORKER_SIM_CONTAINER="aiworker_humble"', done.stdout)


@needs_body
class SizesAreSaidFirst(unittest.TestCase):
    def test_the_container_step_gets_the_image_and_venv_sizes(self):
        out = make("-n", "install", "SIM=mujoco").stdout
        self.assertRegex(out, r'SIM_SIZE_mujoco="about [^"]*GB')
        self.assertRegex(out, r'SIM_IMAGE_SIZE="about [^"]*GB')

    def test_the_model_download_says_its_size_before_it_clones(self):
        with tempfile.TemporaryDirectory() as folder:
            scripts = Path(folder) / "sim" / "scripts"
            scripts.mkdir(parents=True)
            shutil.copy(ROOT / "sim" / "scripts" / "fetch_models.sh", scripts)
            shutil.copy(ROOT / "sim" / "assets.lock", scripts.parent)  # the commit it downloads
            git = Path(folder) / "git"
            git.write_text('#!/bin/sh\necho "GIT $*"\n')
            git.chmod(0o755)
            env = {**os.environ, "PATH": f"{folder}:{os.environ['PATH']}"}
            done = subprocess.run(["bash", str(scripts / "fetch_models.sh")], env=env,
                                  capture_output=True, text=True, timeout=60)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertIn("MB", done.stdout.split("GIT ")[0])  # said before the first git command


@needs_body
class RefusalsBeforeDownloads(unittest.TestCase):
    def test_a_run_with_host_downloads_asks_the_container_script_to_guard_first(self):
        out = make("-n", "run", "SIM=mujoco").stdout
        self.assertLess(out.index("mk/sh/container.sh guard"), out.index("fetch_models.sh"))

    def test_install_issac_refuses_a_robot_body_outside_the_mounted_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            outside = Path(folder) / "robot_body"
            outside.symlink_to(body_folder())
            done = make("install", "SIM=issac", body=outside)
            self.assertNotEqual(done.returncode, 0, done.stdout)
            self.assertIn(f"{outside} is not under", done.stdout)
            self.assertNotIn("exec", done.stdout)  # docker (echoed here) was not reached


@needs_body
class OnePipList(unittest.TestCase):
    def test_isaac_into_a_python_uses_robot_body_s_list_and_this_repo_has_none(self):
        text = (ROOT / "sim" / "scripts" / "install_pkgs.sh").read_text()
        self.assertNotIn("pypi.nvidia.com", text)
        out = make("-n", "install", "SIM=issac", "USE_CURRENT=1", "FORCE=1").stdout
        self.assertIn('mk/isaac/setup_issac.sh" into', out)


if __name__ == "__main__":
    unittest.main()
