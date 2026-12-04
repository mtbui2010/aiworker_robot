"""`make check SIM=issac` installs what is missing (like SIM=mujoco): dry runs with DOCKER=echo, the container script against a FAKE docker.

The defaults of the Isaac pins are DATA in sim/docker/ros/jazzy.env (with their source); the command line wins over them.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))  # helpers next to the tests, also under `-m unittest tests.<module>`
from body_needed import needs_body  # noqa: E402
from test_container import FAKE_DOCKER, Fake  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
INSTALL_PKGS = ROOT / "sim" / "scripts" / "install_pkgs.sh"
SETUP = ROOT / "sim" / "isaac" / "setup_issac.sh"
# the recorded defaults of jazzy.env (values with '=' and '[ ]' must survive the Makefile's env reader)
SPEC = "isaacsim[all,extscache]==6.2.0.0"
TORCH = "torch==2.11.0"
TORCH_INDEX = "https://download.pytorch.org/whl/cu128"
LAB = "isaaclab==3.0.0"


def make(*args):
    """Dry run with DOCKER=echo from a top-level make."""
    env = {k: v for k, v in os.environ.items() if k not in ("MAKELEVEL", "MAKEFLAGS", "MFLAGS", "ISSAC_SPEC", "AUTO_INSTALL")}
    return subprocess.run(["make", "--no-print-directory", "-n", "DOCKER=echo", *args], cwd=ROOT, capture_output=True, text=True, env=env)


@needs_body
class EnsureStep(unittest.TestCase):
    def test_run_issac_has_the_ensure_step_by_default_before_the_run(self):
        out = make("check", "SIM=issac", "ROS_DISTRO=jazzy").stdout
        self.assertIn("aiworker_container.sh ensure-issac", out)
        self.assertLess(out.index("ensure-issac"), out.index("issac_view.py"))

    def test_auto_install_0_drops_the_ensure_step(self):
        out = make("check", "SIM=issac", "ROS_DISTRO=jazzy", "AUTO_INSTALL=0").stdout
        self.assertNotIn("ensure-issac", out)
        self.assertIn("setup_issac.sh check", out)  # the old check-only behaviour stays

    def test_the_dry_run_runs_no_docker(self):
        out = make("check", "SIM=issac", "ROS_DISTRO=jazzy").stdout
        self.assertNotIn("docker ", out.replace("DOCKER=", ""))

    def test_ports_are_unchanged(self):
        self.assertIn("PORT=8212", make("check", "SIM=issac", "ROS_DISTRO=jazzy").stdout)


@needs_body
class Defaults(unittest.TestCase):
    def test_jazzy_pins_come_from_the_release_file_with_equals_and_brackets_intact(self):
        out = make("check", "SIM=issac", "ROS_DISTRO=jazzy").stdout
        for text in (f'ISSAC_SPEC="{SPEC}"', f'ISSAC_TORCH_SPEC="{TORCH}"', f'ISSAC_TORCH_INDEX="{TORCH_INDEX}"',
                     f'ISSAC_LAB_SPEC="{LAB}"', 'ISSAC_PYTHON="3.12"'):
            self.assertIn(text, out)

    def test_the_command_line_wins(self):
        out = make("check", "SIM=issac", "ROS_DISTRO=jazzy", "ISSAC_SPEC=my==1", "ISSAC_LAB_SPEC=lab==2").stdout
        self.assertIn('ISSAC_SPEC="my==1"', out)
        self.assertIn('ISSAC_LAB_SPEC="lab==2"', out)
        self.assertNotIn(SPEC, out)

    def test_install_without_a_spec_works_on_jazzy(self):
        out = make("install", "SIM=issac", "ROS_DISTRO=jazzy").stdout
        self.assertIn(f'ISSAC_SPEC="{SPEC}"', out)

    def test_humble_has_no_default_and_is_refused_before_any_docker_command(self):
        env = {k: v for k, v in os.environ.items() if k not in ("MAKELEVEL", "MAKEFLAGS", "MFLAGS", "ISSAC_SPEC")}
        r = subprocess.run(["make", "--no-print-directory", "check", "SIM=issac", "ROS_DISTRO=humble", "DOCKER=echo"], cwd=ROOT,
                           capture_output=True, text=True, env=env)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("ISSAC_SPEC", r.stdout + r.stderr)
        self.assertNotIn("ensure-issac", r.stdout)  # the container script never ran


class EnsureScript(unittest.TestCase):
    """aiworker_container.sh ensure-issac against the fake docker (the fake also answers the `import isaaclab` check)."""

    @classmethod
    def setUpClass(cls):
        import test_container
        test_container.FAKE_DOCKER = FAKE_DOCKER.replace(
            '*"test -x"*)', '*"import isaaclab"*) [ -f "$S/venv_issac_venv" ] && [ ! -f "$S/isaaclab_broken" ] ;;\n          *"test -x"*)')

    @classmethod
    def tearDownClass(cls):
        import test_container
        test_container.FAKE_DOCKER = FAKE_DOCKER

    def test_first_run_makes_container_robot_venv_then_issac_venv_and_says_what_is_coming(self):
        fake = Fake(self)
        r = fake.run("ensure-issac", ISSAC_SPEC="pkg==1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertLess(fake.first("compose"), fake.first("setup_api.sh"))
        self.assertLess(fake.first("setup_api.sh"), fake.first("setup_issac.sh"))
        self.assertIn("29 GB", r.stdout)
        self.assertIn("AUTO_INSTALL=0", r.stdout)

    def test_a_working_issac_venv_means_no_install_and_no_notice(self):
        fake = Fake(self, have=("image", "container", "venv_aiworker_venv", "venv_issac_venv"))
        r = fake.run("ensure-issac", ISSAC_SPEC="pkg==1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(fake.first("setup_issac.sh"), -1)
        self.assertEqual(fake.first("setup_api.sh"), -1)
        self.assertNotIn("29 GB", r.stdout)

    def test_a_venv_where_import_isaaclab_fails_is_installed_again(self):
        fake = Fake(self, have=("image", "container", "venv_aiworker_venv", "venv_issac_venv", "isaaclab_broken"))
        fake.run("ensure-issac", ISSAC_SPEC="pkg==1")
        self.assertNotEqual(fake.first("setup_issac.sh"), -1)

    def test_the_default_pins_come_from_the_release_file_when_unset(self):
        fake = Fake(self)
        r = fake.run("ensure-issac")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        call = next(c for c in fake.calls if "setup_issac.sh" in c)
        for text in (f"ISSAC_SPEC={SPEC}", f"ISSAC_TORCH_SPEC={TORCH}", f"ISSAC_LAB_SPEC={LAB}", "ISSAC_PYTHON=3.12"):
            self.assertIn(text, call)

    def test_an_explicit_spec_wins_over_the_file(self):
        fake = Fake(self)
        fake.run("ensure-issac", ISSAC_SPEC="pkg==1")
        call = next(c for c in fake.calls if "setup_issac.sh" in c)
        self.assertIn("ISSAC_SPEC=pkg==1", call)
        self.assertNotIn(SPEC, call)

    def test_no_default_means_refusal_before_any_docker_command(self):
        fake = Fake(self)
        r = fake.run("ensure-issac", ROS_DISTRO="humble")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("ISSAC_SPEC", r.stdout)
        self.assertEqual(fake.calls, [])


class Pins(unittest.TestCase):
    def pkgs(self, **env):
        base = {k: v for k, v in os.environ.items() if not k.startswith("ISSAC_")}
        return subprocess.run(["bash", str(INSTALL_PKGS), "issac", "python3"], capture_output=True, text=True,
                              env={**base, "DRY_RUN": "1", "ROS_DISTRO": "jazzy", **env})

    def test_install_pkgs_uses_the_file_defaults_torch_first_then_isaac_then_lab(self):
        r = self.pkgs()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        out = r.stdout
        self.assertIn(TORCH, out)
        self.assertIn(TORCH_INDEX, out)
        self.assertLess(out.index(TORCH), out.index("isaacsim"))
        self.assertLess(out.index("isaacsim"), out.index(LAB))

    def test_install_pkgs_command_line_wins(self):
        out = self.pkgs(ISSAC_SPEC="my==1", ISSAC_TORCH_SPEC="t==9", ISSAC_LAB_SPEC="").stdout
        self.assertIn("my==1", out)
        self.assertIn("t==9", out)
        self.assertNotIn("isaacsim", out)

    def test_install_pkgs_without_any_default_is_refused(self):
        r = self.pkgs(ROS_DISTRO="humble")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("ISSAC_SPEC", r.stdout)

    def test_setup_script_takes_the_python_default_from_the_file(self):
        base = {k: v for k, v in os.environ.items() if not k.startswith("ISSAC_")}
        r = subprocess.run(["bash", str(SETUP), "check"], capture_output=True, text=True,
                           env={**base, "ROS_DISTRO": "jazzy", "SIM_ROOT": str(ROOT / "sim"), "VENV_ROOT": "/nonexistent_venv_root"})
        self.assertIn("3.12", r.stdout)  # either "python 3.12 (= ISSAC_PYTHON)" or "ISSAC_PYTHON=3.12 but ..."


if __name__ == "__main__":
    unittest.main()
