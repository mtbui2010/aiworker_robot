"""The Isaac setup, GPU check, EULA refusal and release pins are robot_body's: this repo keeps no copy of them.

Dry runs with DOCKER=echo and the container script against the fake docker: no docker, no GPU.
"""
import offline_guard  # noqa: F401  (first: the suite must not reach a running sim)
import os
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))  # helpers next to the tests
from body_needed import body_folder, needs_body  # noqa: E402
from test_container import Fake  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SHARED_SETUP = "/aiworker_parent/robot_body/mk/isaac/setup_issac.sh"  # as the container sees it
OWN_COPIES = ("sim/isaac/setup_issac.sh", "sim/isaac/gpu_free.sh")


def make_dry(*args):
    """`make -n` from a top-level make, without the pins or releases of the calling shell."""
    env = {k: v for k, v in os.environ.items()
           if k not in ("MAKELEVEL", "MAKEFLAGS", "MFLAGS", "AUTO_INSTALL", "ROS_DISTRO", "SIM")
           and not k.startswith("ISSAC_")}
    body = body_folder()
    words = ["DOCKER=echo"] + ([f"ROBOT_BODY_DIR={body}"] if body else [])
    return subprocess.run(["make", "--no-print-directory", "-n", *words, *args], cwd=ROOT,
                          capture_output=True, text=True, env=env).stdout


class NoOwnCopies(unittest.TestCase):
    def test_the_repo_has_no_own_setup_script_or_gpu_check(self):
        for name in OWN_COPIES:
            self.assertFalse((ROOT / name).exists(), name)

    def test_the_release_files_hold_no_isaac_pins(self):
        for release in (ROOT / "sim" / "docker" / "ros").glob("*.env"):
            self.assertNotRegex(release.read_text(), r"(?m)^ISSAC_", release.name)

    def test_the_isaac_makefile_has_no_own_run_flow_or_eula_refusal(self):
        text = (ROOT / "mk" / "issac.mk").read_text()
        for goal in ("run-issac", "terminate-issac", "status-issac", "logs-issac"):
            self.assertNotRegex(text, rf"(?m)^{goal}:(?!.*-view)", goal)
        self.assertNotIn("OMNI_KIT_ACCEPT_EULA ?=", text)
        self.assertNotIn("ISSAC_EULA_CHECK", text)

    def test_the_container_script_reads_no_pins_of_its_own(self):
        text = (ROOT / "sim" / "scripts" / "aiworker_container.sh").read_text()
        self.assertNotIn("load_issac_pins", text)
        self.assertNotIn("about 29 GB", text)  # the size is the shared pins file's


@needs_body
class EveryPathUsesTheSharedScript(unittest.TestCase):
    def test_one_shot_check_install_and_run_name_the_shared_setup_script(self):
        for args in (("check", "SIM=issac"), ("install", "SIM=issac"), ("run", "SIM=issac"),
                     ("venv-issac", "SIM=issac"), ("build-issac",)):
            out = make_dry(*args)
            self.assertIn("mk/isaac/setup_issac.sh", out, args)
            self.assertNotIn("/sim/isaac/setup_issac.sh", out, args)

    def test_run_issac_installs_by_itself_like_mujoco(self):
        for mode in ("mujoco", "issac"):
            self.assertIn(f"aiworker_container.sh ensure-{mode}", make_dry("run", f"SIM={mode}"))

    def test_build_issac_still_gets_the_shared_pins(self):
        self.assertIn('ISSAC_SPEC="isaacsim[all,extscache]==6.2.0.0"', make_dry("build-issac"))


class ScriptByHand(unittest.TestCase):
    def test_the_default_setup_script_of_the_container_script_is_the_shared_one(self):
        fake = Fake(self)
        done = fake.run("ensure-issac", ISSAC_SPEC="pkg==1")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertTrue(any(f"bash {SHARED_SETUP} setup" in call for call in fake.calls), fake.calls)
        self.assertIn("29 GB", done.stdout)


if __name__ == "__main__":
    unittest.main()
