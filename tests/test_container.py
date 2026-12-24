"""The AI Worker's container declaration (robot_body docs/container_contract.md).

The image, the compose file and the container script are robot_body's and are tested there; here: what this robot
declares and what make hands to the shared script. Dry runs only: no docker.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))  # helpers next to the tests, also under `-m unittest tests.<module>`
from body_needed import body_folder, needs_body  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def main_checkout():
    """The repo's main checkout: the folder the container gets writable (a worktree is read only there)."""
    done = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                          capture_output=True, text=True)
    return Path(done.stdout.strip()).parent if done.returncode == 0 else ROOT


def dry(*words):
    env = {k: v for k, v in os.environ.items()
           if k not in ("MAKELEVEL", "MAKEFLAGS", "MFLAGS", "ROS_DISTRO", "SIM", "AIWORKER_DATA_ROOT")
           and not k.startswith("BOX_")}
    done = subprocess.run(["make", "--no-print-directory", "-n", "DOCKER=echo", *words], cwd=ROOT,
                          capture_output=True, text=True, env=env)
    assert done.returncode == 0, done.stderr
    return done.stdout


class NoFormatOfItsOwn(unittest.TestCase):
    def test_there_is_no_dockerfile_compose_file_or_container_script(self):
        for path in ("sim/docker/Dockerfile", "sim/docker-compose.yml", "sim/docker-compose.gpu.yml",
                     "sim/scripts/aiworker_container.sh"):
            self.assertFalse((ROOT / path).exists(), path)


@needs_body
class Declaration(unittest.TestCase):
    def test_install_hands_the_declaration_to_the_shared_script(self):
        out = dry("install", "ROS_DISTRO=jazzy")
        self.assertIn("mk/sh/container.sh install", out)
        data = f"{main_checkout().parent}/aiworker_data"
        for word in ('BOX_ROBOT="aiworker"', 'SIM_CONTAINER="aiworker_jazzy"', 'IMAGE="aiworker:jazzy"',
                     'BOX_APT="sim/docker/ros/common.apt sim/docker/ros/jazzy.apt"', 'BOX_VENV="aiworker_venv"',
                     'BOX_PIP="sim/requirements/robot.txt"', 'BOX_PIP_mujoco="sim/requirements/mujoco.txt"',
                     'BOX_VENV_mujoco="mujoco_venv"', f"{data}:/nas", f"{data}/hf_cache:/hf_cache",
                     "MUJOCO_GL=egl", "RMW_IMPLEMENTATION=rmw_fastrtps_cpp", "HF_HUB_CACHE=/hf_cache",
                     'RUN_DOMAIN_ID="52"'):
            self.assertIn(word, out)

    def test_the_default_mode_rw_mounts_only_the_writable_workdir(self):
        main = main_checkout()
        self.assertIn(f'SIM_MOUNTS="/workdir:{main.parent}"', dry("install"))  # mk/container.mk: BOX_WORKDIR_MODE ?= rw

    def test_the_mode_ro_mounts_the_workdir_and_the_main_checkout(self):
        main = main_checkout()
        out = dry("install", "BOX_WORKDIR_MODE=ro")
        self.assertIn(f'SIM_MOUNTS="/workdir:{main.parent} /workdir/{main.name}:{main}"', out)

    def test_the_sim_runs_the_code_of_this_checkout_and_writes_into_sim_out(self):
        line = next(l for l in dry("run", "SIM=mujoco").splitlines() if l.endswith("run_scene.sh start"))
        self.assertIn(f"-w /workdir/{ROOT.name} ", line)
        self.assertIn(f"-e PYTHONPATH=/workdir/{ROOT.name}:", line)
        self.assertIn(f"-e SIM_OUT=/workdir/{main_checkout().name}/sim/out", line)

    def test_the_apt_lists_exist(self):
        for name in ("common.apt", "humble.apt", "jazzy.apt"):
            self.assertTrue((ROOT / "sim" / "docker" / "ros" / name).is_file(), name)


class RunSceneWrites(unittest.TestCase):
    def test_pid_files_logs_and_manifest_go_to_sim_out(self):
        text = (ROOT / "sim" / "scripts" / "run_scene.sh").read_text()
        self.assertIn("OUT=${RUN_OUT:-${SIM_OUT:-$SIM/out}}", text)
        self.assertIn('SCENE_MANIFEST_DIR="$OUT/manifest"', text)
        for old in ("/aiworker_parent", "setup_api.sh"):
            self.assertNotIn(old, text)


class NoLeftOversOfTheOldFormat(unittest.TestCase):
    """What the release files and the site say must not describe a container format this repo no longer has."""

    def test_the_release_files_name_no_dockerfile_or_image_user(self):
        for name in ("humble.env", "jazzy.env"):
            text = (ROOT / "sim" / "docker" / "ros" / name).read_text()
            for old in ("Dockerfile", "UID1000_USER"):  # the user is made by robot_body's one image
                self.assertNotIn(old, text, name)

    def test_the_site_describes_the_shared_format(self):
        text = (ROOT / "website" / "docs" / "containers.md").read_text()
        for old in ("docker-compose", "/aiworker_parent", "AIWORKER_GPU", "inside the container |"):
            self.assertNotIn(old, text)
        for new in ("robot_body", "/workdir", "named volume"):
            self.assertIn(new, text)


def make(*words):
    """A real make (no dry run) without anything of the caller's make or shell settings."""
    env = {k: v for k, v in os.environ.items()
           if k not in ("MAKELEVEL", "MAKEFLAGS", "MFLAGS", "ROS_DISTRO", "SIM", "PORT")}
    return subprocess.run(["make", "--no-print-directory", "RUN_VERDICT=0", *words], cwd=ROOT,
                          capture_output=True, text=True, env=env, timeout=120)


def fake_python_without(folder, module):
    """A `python` that does everything except importing `module`."""
    tool = Path(folder) / "python"
    tool.write_text(f'#!/bin/sh\ncase "$*" in *"import {module}"*) exit 1 ;; esac\nexit 0\n')
    tool.chmod(0o755)
    return tool


@needs_body
class AnotherContainerName(unittest.TestCase):
    """SIM_CONTAINER=<name> on the make line must reach every call, not only the install."""

    def test_run_status_logs_and_terminate_use_the_given_name(self):
        for words in (("run", "SIM=mujoco"), ("status", "SIM=mujoco"), ("logs", "SIM=mujoco"),
                      ("terminate-mujoco",)):
            out = dry(*words, "SIM_CONTAINER=mine")
            self.assertIn(" mine bash sim/scripts/run_scene.sh", out, words)
            self.assertNotIn("aiworker_humble", out, words)

    def test_the_verdict_names_that_container_in_its_log_and_stop_words(self):
        for name in ("SIM_CONTAINER", "AIWORKER_SIM_CONTAINER"):
            spec = make("--eval", "show-spec:;$(info $(RUN_SPEC_mujoco))", "show-spec",
                        "SIM=mujoco", f"{name}=mine").stdout.splitlines()
            self.assertIn(f"stop=make terminate-mujoco {name}=mine", spec)
            self.assertTrue(any(line.startswith("log=mine:") for line in spec), spec)


class Messages(unittest.TestCase):
    def test_a_robot_body_without_the_repo_helpers_is_named_as_too_old(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "mk").mkdir()
            for name in ("robot.mk", "container.mk"):
                (Path(folder) / "mk" / name).write_text("")
            for goal in ("install", "run", "status", "terminate-mujoco"):
                done = make(goal, f"ROBOT_BODY_DIR={folder}", "SIM=mujoco")
                self.assertNotEqual(done.returncode, 0, goal)
                self.assertIn("too old (no mk/repo.mk)", done.stderr, goal)

    def test_a_robot_body_without_the_container_format_is_named_as_too_old(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "mk").mkdir()
            (Path(folder) / "mk" / "robot.mk").write_text("")
            for goal in ("install", "check", "run"):
                done = make(goal, f"ROBOT_BODY_DIR={folder}", "SIM=mujoco")
                self.assertNotEqual(done.returncode, 0, goal)
                self.assertIn("too old", done.stderr, goal)

    @needs_body
    def test_check_with_a_python_without_mujoco_is_one_line_that_says_the_fix(self):
        with tempfile.TemporaryDirectory() as folder:
            done = make("check", f"ROBOT_BODY_DIR={body_folder()}", f"PY={fake_python_without(folder, 'mujoco')}")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("cannot import mujoco", done.stdout)
        self.assertIn("PY=<", done.stdout)

    @needs_body
    def test_help_lists_install_once(self):
        lines = make("help").stdout.splitlines()
        self.assertEqual(len([line for line in lines if line.startswith("  install\t")]), 1)


if __name__ == "__main__":
    unittest.main()
