"""The container script (sim/scripts/aiworker_container.sh) and the compose files, run against a FAKE docker (no docker, no network).

The fake keeps its state in a folder (image, container, venvs) and logs every call, so the tests read what would have been run, in order.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import re
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "sim" / "scripts" / "aiworker_container.sh"
COMPOSE = ROOT / "sim" / "docker-compose.yml"
GPU = ROOT / "sim" / "docker-compose.gpu.yml"

# a docker that remembers: `build` makes the image, `compose up` the container, the setup scripts the venvs
FAKE_DOCKER = r'''#!/bin/bash
S=$FAKE_STATE
echo "$*" >> "$S/log"
case "$1" in
  info) if [ "$2" = "--format" ]; then echo "${FAKE_RUNTIMES:-{\"runc\":{}}}"; fi; exit 0 ;;
  build) touch "$S/image"; exit 0 ;;
  image) [ -f "$S/image" ] ;;
  container) [ -f "$S/container" ] && [ "${@: -1}" = aiworker_jazzy ] || exit 1
             case "$*" in
               *State.Status*) echo running ;;
               *Config.Image*) echo "${FAKE_CONTAINER_IMAGE:-aiworker:jazzy}" ;;
               *'"/aiworker_parent"'*) echo "${FAKE_PARENT_DIR:-$AIWORKER_PARENT}" ;;
               *Destination*"/sim"*) echo "$FAKE_SIM_DIR" ;;
               *Mounts*) echo "/sim /aiworker_parent /nas /hf_cache " ;;
             esac ;;
  compose) touch "$S/container" ;;
  exec) case "$*" in
          *"setup_api.sh check") [ -f "$S/venv_aiworker_venv" ] ;;
          *"setup_mujoco.sh check") [ -f "$S/venv_mujoco_venv" ] ;;
          *"setup_issac.sh check") [ -f "$S/venv_issac_venv" ] && [ ! -f "$S/isaaclab_broken" ] ;;
          *"test -x"*) v=$(echo "$*" | sed -E 's|.*/venv/([a-z_]+)/bin/python.*|\1|'); [ -f "$S/venv_$v" ] ;;
          *setup_api.sh*) touch "$S/venv_aiworker_venv" ;;
          *setup_mujoco.sh*) touch "$S/venv_mujoco_venv" ;;
          *setup_issac.sh*) touch "$S/venv_issac_venv" ;;
        esac ;;
esac
'''


class Fake:
    """One run of the script with the fake docker; `calls` is the list of docker command lines it made."""

    def __init__(self, test, **state):
        self.tmp = tempfile.TemporaryDirectory()
        test.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.state = self.dir / "state"
        self.state.mkdir()
        for name in state.get("have", ()):
            (self.state / name).write_text("")
        self.docker = self.dir / "docker"
        self.docker.write_text(FAKE_DOCKER)
        self.docker.chmod(self.docker.stat().st_mode | stat.S_IEXEC)
        self.data = self.dir / "data"

    def run(self, *args, **env):
        base = {"DOCKER": str(self.docker), "FAKE_STATE": str(self.state), "FAKE_SIM_DIR": str(ROOT / "sim"), "ROS_DISTRO": "jazzy",
                "RUN_DOMAIN_ID": "52", "AIWORKER_DATA_ROOT": str(self.data), "AIWORKER_PARENT": str(self.dir)}
        result = subprocess.run(["bash", str(SCRIPT), *args], capture_output=True, text=True, env={**os.environ, **base, **env}, timeout=60)
        log = self.state / "log"
        self.calls = log.read_text().splitlines() if log.exists() else []
        return result

    def first(self, needle):
        """Index of the first docker call that contains the text (-1 when none)."""
        return next((i for i, c in enumerate(self.calls) if needle in c), -1)

    def text(self):
        return "\n".join(self.calls)


class Names(unittest.TestCase):
    def test_the_first_install_makes_image_container_then_only_aiworker_venv(self):
        fake = Fake(self)
        result = fake.run("venv-aiworker")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        build, up, setup = fake.first("build -t aiworker:jazzy"), fake.first("compose -p aiworker_jazzy"), fake.first("setup_api.sh")
        self.assertTrue(0 <= build < up < setup, fake.text())
        self.assertIn("docker-compose.yml", fake.calls[up])
        self.assertNotIn("mujoco", fake.text().lower(), "the plain install must not touch the sim venvs")
        self.assertNotIn("issac", fake.text().lower())

    def test_only_the_new_names_appear(self):
        fake = Fake(self)
        fake.run("venv-mujoco")
        self.assertIn("aiworker_jazzy", fake.text())
        # the one look at the old container (a read-only inspect) is allowed; nothing that changes anything names it
        changing = "\n".join(c for c in fake.calls if not c.startswith(("container inspect", "image inspect", "info")))
        self.assertNotIn("aiworker_sim_", changing)
        self.assertNotIn("aiworker-sim", fake.text())
        self.assertNotIn("aiworker-base", fake.text())
        self.assertNotIn("docker-compose.local", fake.text())

    def test_an_existing_container_is_kept(self):
        fake = Fake(self, have=("image", "container"))
        result = fake.run("up")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(fake.first("compose"), -1, "a running container must not be created again")
        self.assertEqual(fake.first("build"), -1)

    def test_a_container_of_another_release_under_the_name_is_refused(self):
        fake = Fake(self, have=("image", "container"))
        result = fake.run("up", FAKE_CONTAINER_IMAGE="aiworker:humble")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(fake.first("compose"), -1)
        self.assertIn("refused", result.stdout)


class Venvs(unittest.TestCase):
    def test_sim_mujoco_makes_the_container_first_then_mujoco_venv_and_the_robot_venv(self):
        fake = Fake(self)
        result = fake.run("venv-mujoco")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        up, robot, sim = fake.first("compose"), fake.first("setup_api.sh"), fake.first("setup_mujoco.sh")
        self.assertTrue(0 <= up < robot < sim, fake.text())
        self.assertEqual(fake.first("setup_issac"), -1, "the other sim's venv is not touched")
        self.assertTrue((fake.state / "venv_mujoco_venv").exists())

    def test_the_robot_venv_is_kept_when_it_exists(self):
        fake = Fake(self, have=("image", "container", "venv_aiworker_venv"))
        fake.run("venv-mujoco")
        self.assertEqual(fake.first("setup_api.sh setup"), -1)
        self.assertNotEqual(fake.first("setup_mujoco.sh"), -1)

    def test_the_venv_root_is_inside_the_container_and_passed_on(self):
        fake = Fake(self)
        fake.run("venv-mujoco")
        for call in fake.calls:
            if "setup_" in call:
                self.assertIn("VENV_ROOT=/venv", call)

    def test_issac_needs_its_spec_and_runs_no_docker_without_it(self):
        fake = Fake(self)
        result = fake.run("venv-issac", ROS_DISTRO="humble")   # no Isaac default by hand or on humble (see tests/test_issac_auto.py)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ISSAC_SPEC", result.stdout)
        self.assertEqual(fake.calls, [], "the spec is checked before any docker command")

    def test_issac_makes_only_issac_venv_and_the_robot_venv(self):
        fake = Fake(self)
        result = fake.run("venv-issac", ISSAC_SPEC="pkg==1")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotEqual(fake.first("setup_issac.sh"), -1)
        self.assertEqual(fake.first("setup_mujoco"), -1)
        self.assertTrue(any("ISSAC_SPEC=pkg==1" in c for c in fake.calls))


class StaleMounts(unittest.TestCase):
    """A container that mounts other code is refused before anything changes; only RECREATE=1 replaces it."""

    def test_another_checkout_is_refused(self):
        for verb in ("up", "venv-aiworker", "ensure-mujoco", "check", "check-mujoco"):
            fake = Fake(self, have=("image", "container"))
            result = fake.run(verb, FAKE_SIM_DIR="/elsewhere/sim")
            self.assertNotEqual(result.returncode, 0, verb)
            self.assertIn("RECREATE=1", result.stdout)
            self.assertIn("/elsewhere/sim", result.stdout)
            self.assertEqual((fake.first("compose"), fake.first("exec")), (-1, -1), verb)

    def test_another_parent_folder_is_refused(self):
        fake = Fake(self, have=("image", "container"))
        result = fake.run("up", FAKE_PARENT_DIR="/elsewhere")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("/aiworker_parent", result.stdout)

    def test_recreate_makes_it_again(self):
        fake = Fake(self, have=("image", "container"))
        result = fake.run("up", FAKE_SIM_DIR="/elsewhere/sim", RECREATE="1")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotEqual(fake.first("up -d --force-recreate"), -1)

    def test_check_creates_nothing_on_a_bare_machine(self):
        fake = Fake(self)
        result = fake.run("check-mujoco")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("make install SIM=mujoco", result.stdout)
        self.assertEqual((fake.first("build"), fake.first("compose"), fake.first("exec")), (-1, -1, -1))


class Gpu(unittest.TestCase):
    def compose_call(self, **env):
        fake = Fake(self)
        fake.run("up", **env)
        return next(c for c in fake.calls if c.startswith("compose"))

    def test_no_nvidia_runtime_means_no_overlay(self):
        self.assertNotIn("docker-compose.gpu.yml", self.compose_call())

    def test_the_nvidia_runtime_adds_the_overlay(self):
        self.assertIn("docker-compose.gpu.yml", self.compose_call(FAKE_RUNTIMES='{"nvidia":{},"runc":{}}'))

    def test_gpu_0_never_and_gpu_1_always(self):
        self.assertNotIn("docker-compose.gpu.yml", self.compose_call(AIWORKER_GPU="0", FAKE_RUNTIMES='{"nvidia":{}}'))
        self.assertIn("docker-compose.gpu.yml", self.compose_call(AIWORKER_GPU="1"))


class ComposeFiles(unittest.TestCase):
    def test_no_mount_for_venvs_and_the_parent_mount_is_aiworker_parent(self):
        text = COMPOSE.read_text()
        volumes = [l.strip() for l in text.splitlines() if l.strip().startswith("- ") and ":" in l and "/" in l and not l.strip().startswith("- ROS")]
        self.assertFalse([v for v in volumes if re.search(r":/venv\b", v)], "the venvs are NOT bind-mounted")
        self.assertIn(":/aiworker_parent:ro", text)
        self.assertIn("VENV_ROOT", text, "the container knows its venv root")

    def test_the_main_compose_has_no_gpu_request_and_the_overlay_has_it(self):
        main = "\n".join(l for l in COMPOSE.read_text().splitlines() if not l.lstrip().startswith("#"))
        self.assertNotIn("runtime: nvidia", main)
        self.assertNotIn("NVIDIA_", main)
        self.assertIn("runtime: nvidia", GPU.read_text())

    def test_one_image_without_the_sim_python_packages(self):
        docker = ROOT / "sim" / "docker"
        self.assertTrue((docker / "Dockerfile").exists())
        self.assertFalse((docker / "Dockerfile.sim").exists(), "one image: no second layer with the sim's pip packages")
        self.assertFalse((docker / "Dockerfile.base").exists())
        code = "\n".join(l for l in (docker / "Dockerfile").read_text().splitlines() if not l.lstrip().startswith("#"))
        for forbidden in ("mujoco>=", "trimesh", "coacd", "pip install", "torch"):
            self.assertNotIn(forbidden, code)
        self.assertIn("python3-venv", (docker / "ros" / "common.apt").read_text())


if __name__ == "__main__":
    unittest.main()
