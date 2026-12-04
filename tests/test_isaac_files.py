"""The Isaac flow files: targets, dry-run commands, the spec refusal, import without Isaac Lab (no docker, no GPU)."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MK = ROOT / "mk" / "issac.mk"
VIEW = ROOT / "sim" / "isaac" / "issac_view.py"
SETUP = ROOT / "sim" / "isaac" / "setup_issac.sh"
TARGETS = ("build-issac", "run-issac", "check-issac", "terminate-issac", "status-issac", "logs-issac")
# the variables the root Makefile provides, and the stub of its venv target (container first, then issac_venv)
STUB = f"DOCKER ?= echo\nSIM_CONTAINER ?= test_container\nPY ?= true\n.PHONY: venv-issac\nvenv-issac:\n\t@echo STUB-VENV\n-include {MK}\n"


def make(*args):
    """Run make in a temp dir with a tiny Makefile that includes mk/issac.mk."""
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "Makefile").write_text(STUB)
        return subprocess.run(["make", "-C", d, *args], capture_output=True, text=True)


class Targets(unittest.TestCase):
    def test_all_targets_are_defined(self):
        text = MK.read_text()
        for t in TARGETS:
            self.assertRegex(text, rf"(?m)^{t}:", t)

    def test_dry_run_commands(self):
        out = make("-n", "check-issac", "ISSAC_SPEC=pkg==X", "ISSAC_URDF=/sim/m.urdf").stdout
        self.assertIn("echo exec test_container bash /sim/isaac/setup_issac.sh check", out.replace('"', ""))
        self.assertIn("/venv/issac_venv/bin/python isaac/issac_view.py", out)
        self.assertIn("--urdf /sim/m.urdf", out)

    def test_other_targets_use_docker_variable(self):
        for t in ("terminate-issac", "status-issac", "logs-issac"):
            out = make("-n", t).stdout
            self.assertIn("echo exec test_container", out, t)

    def test_build_runs_spec_check_then_the_container_venv_step(self):
        out = make("-n", "build-issac", "ISSAC_SPEC=pkg==X").stdout
        self.assertLess(out.index("ISSAC_SPEC=pkg==X"), out.index("STUB-VENV"))


class RunIsTheLiveService(unittest.TestCase):
    """`run` starts the live servers (tests/test_issac_live.py has the details); it never starts the one-shot view."""

    def test_run_calls_the_scene_script_and_never_the_view(self):
        r = make("-n", "run-issac", "AUTO_INSTALL=0")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("run_scene.sh start", r.stdout)
        self.assertNotIn("issac_view.py", r.stdout)


class SpecRefusal(unittest.TestCase):
    def test_run_refuses_without_spec(self):
        r = make("check-issac", "AUTO_INSTALL=0")   # the check-only behaviour (the default AUTO_INSTALL=1 is in test_issac_auto.py)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("ISSAC_SPEC is not set", r.stdout + r.stderr)
        self.assertNotIn("exec", r.stdout.replace("set ISSAC_SPEC", ""))   # no docker command ran

    def test_run_with_auto_install_also_refuses_without_spec_before_the_ensure_step(self):
        r = make("check-issac")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("ISSAC_SPEC is not set", r.stdout + r.stderr)
        self.assertNotIn("ensure-issac", r.stdout)

    def test_build_refuses_without_spec_before_docker(self):
        r = make("build-issac")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("set ISSAC_SPEC", r.stdout)
        self.assertNotIn("STUB-VENV", r.stdout)


class Files(unittest.TestCase):
    def test_view_imports_without_isaaclab(self):
        code = f"import importlib.util as u; s=u.spec_from_file_location('v', r'{VIEW}'); m=u.module_from_spec(s); " \
               "s.loader.exec_module(m); import sys; assert 'isaaclab' not in sys.modules; m.parse_args(['--urdf','x.urdf'])"
        r = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_view_needs_a_urdf(self):
        r = subprocess.run([sys.executable, str(VIEW)], capture_output=True, text=True, env={"PATH": ""})
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("or --urdf is required", r.stderr)

    def test_setup_script_syntax(self):
        bash = shutil.which("bash")
        self.assertEqual(subprocess.run([bash, "-n", str(SETUP)]).returncode, 0)

    def test_issac_venv_lives_under_the_venv_root_and_pip_comes_from_install_pkgs(self):
        text = SETUP.read_text()
        self.assertIn("${VENV_ROOT:-/venv}/issac_venv", text)
        self.assertNotIn("/sim/.issac_venv", text)
        self.assertIn("install_pkgs.sh", text)  # the one list of pip packages
        self.assertNotIn("pypi.nvidia.com", text)

    def test_no_invented_isaac_version(self):
        pattern = re.compile(r"(isaac\w*|issac\w*)\W{0,12}v?\d+\.\d+", re.I)
        for f in (MK, VIEW, SETUP, ROOT / "docs" / "isaac.md"):
            self.assertIsNone(pattern.search(f.read_text()), f"{f.name} names an Isaac version")


if __name__ == "__main__":
    unittest.main()
