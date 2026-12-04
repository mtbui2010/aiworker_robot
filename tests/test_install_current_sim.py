"""`make install SIM=mujoco|issac USE_CURRENT=1`: the robot packages plus that sim's packages into the current python.

No container, image, venv or docker command. Dry runs (`make -n`) plus the refusals, which exit before any pip.
sim/scripts/install_pkgs.sh with DRY_RUN=1 prints the pip line of each kind.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'sim' / 'scripts' / 'install_pkgs.sh'


def make(*args, dry=True):
    """Run `make [-n] install ARGS` in the repo with a clean make environment."""
    env = {k: v for k, v in os.environ.items() if k not in ('MAKELEVEL', 'MAKEFLAGS', 'MFLAGS')}
    cmd = ['make', '--no-print-directory'] + (['-n'] if dry else []) + ['install', *args]
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, env=env)


def script(kind, *extra_env, python='/x/python'):
    """Run install_pkgs.sh <kind> <python> with DRY_RUN=1 (and KEY=value pairs); returns the completed process."""
    env = {**os.environ, 'DRY_RUN': '1', **dict(e.split('=', 1) for e in extra_env)}
    return subprocess.run(['bash', str(SCRIPT), kind, python], capture_output=True, text=True, env=env)


class InstallCurrentSim(unittest.TestCase):
    def test_sim_mujoco_installs_robot_and_mujoco_packages_into_the_current_python(self):
        out = make('SIM=mujoco', 'USE_CURRENT=1', 'FORCE=1').stdout
        self.assertIn('install_pkgs.sh robot', out)
        self.assertIn('install_pkgs.sh mujoco', out)
        self.assertNotIn('docker', out.lower())
        self.assertNotIn('-m venv', out)
        self.assertNotIn('.venv/bin/python', out)

    def test_without_sim_there_is_no_mujoco(self):
        out = make('USE_CURRENT=1', 'FORCE=1').stdout
        self.assertNotIn('mujoco', out.lower())
        self.assertNotIn('docker', out.lower())

    def test_python_path_implies_use_current_for_a_sim_install(self):
        out = make('SIM=mujoco', 'PYTHON=/opt/some/bin/python', 'FORCE=1').stdout
        self.assertIn('install_pkgs.sh mujoco /opt/some/bin/python', out)
        self.assertNotIn('docker', out.lower())

    def test_sim_issac_calls_the_issac_kind(self):
        out = make('SIM=issac', 'USE_CURRENT=1', 'FORCE=1').stdout
        self.assertIn('install_pkgs.sh issac', out)
        self.assertNotIn('docker', out.lower())

    def test_an_unknown_sim_is_refused(self):
        result = make('SIM=nope', 'USE_CURRENT=1', 'FORCE=1', dry=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('SIM=nope', result.stdout + result.stderr)

    def test_system_python_refused_before_any_pip_with_a_sim(self):
        result = make('SIM=mujoco', 'PYTHON=/usr/bin/python3', dry=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('SYSTEM python', result.stdout + result.stderr)
        self.assertNotIn('pip install', result.stdout)

    def test_missing_interpreter_refused_with_a_sim(self):
        result = make('SIM=mujoco', 'PYTHON=/no/such', dry=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('no usable python', result.stdout + result.stderr)


class InstallPkgsScript(unittest.TestCase):
    def test_robot_lists_the_api_packages_and_the_code_link(self):
        out = script('robot').stdout
        for pkg in ('fastapi', 'msgpack', 'Pillow'):
            self.assertIn(pkg, out)
        self.assertIn('aiworker_code.pth', out)
        self.assertIn('robot_body', out)  # the skills and the e-stop hook import it

    def test_mujoco_lists_mujoco_with_the_pins_of_the_release_file(self):
        out = script('mujoco', 'ROS_DISTRO=humble').stdout
        self.assertIn('mujoco', out)
        self.assertIn('numpy==1.26.4', out)
        self.assertIn('coacd', out)

    def test_mujoco_of_jazzy_carries_the_pip_flag_of_that_release(self):
        self.assertIn('--break-system-packages', script('mujoco', 'ROS_DISTRO=jazzy').stdout)

    def test_issac_needs_the_exact_spec(self):
        result = script('issac')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('ISSAC_SPEC', result.stdout)

    def test_issac_with_a_spec_prints_the_pip_line(self):
        self.assertIn('isaaclab', script('issac', 'ISSAC_SPEC=isaaclab').stdout)

    def test_unknown_kind_is_refused(self):
        self.assertEqual(script('nope').returncode, 2)

    def test_dry_run_creates_nothing(self):
        self.assertEqual(script('robot', python='/no/such/python').returncode, 0)


if __name__ == '__main__':
    unittest.main()
