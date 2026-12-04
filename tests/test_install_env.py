"""`make install`: the container aiworker_<distro> with aiworker_venv by default; USE_CURRENT=1 / PYTHON= install into a python you already have.

Same words as kcare_robot (USE_CURRENT, PYTHON, FORCE). Dry runs (`make -n`) plus the refusals, which exit before any pip.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def make(*args, dry=True):
    """Run `make [-n] install ARGS` in the repo with a clean make environment."""
    env = {k: v for k, v in os.environ.items() if k not in ('MAKELEVEL', 'MAKEFLAGS', 'MFLAGS')}
    cmd = ['make', '--no-print-directory'] + (['-n'] if dry else []) + ['install', *args]
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, env=env)


class InstallEnv(unittest.TestCase):
    def test_default_is_the_container_with_its_venv_not_a_host_venv(self):
        out = make().stdout
        self.assertRegex(out, r'aiworker_container\.sh install\n')  # nothing asked: container first, then aiworker_venv in it
        self.assertNotIn('-m venv', out)
        self.assertNotIn('.venv/bin/python', out)

    def test_use_current_creates_nothing_and_installs_into_the_python_on_path(self):
        out = make('USE_CURRENT=1', 'FORCE=1').stdout
        self.assertNotIn('-m venv', out)
        self.assertIn('-m pip install -q -e .', out)
        self.assertNotIn('.venv/bin/python', out)

    def test_python_picks_that_interpreter_and_implies_use_current(self):
        out = make('PYTHON=/opt/some/bin/python', 'FORCE=1').stdout
        self.assertNotIn('-m venv', out)
        self.assertIn('/opt/some/bin/python -m pip install -q -e .', out)

    def test_use_current_does_not_upgrade_pip_of_your_environment(self):
        out = make('USE_CURRENT=1', 'FORCE=1').stdout
        self.assertNotIn('--upgrade pip', out)

    def test_a_missing_interpreter_is_refused(self):
        result = make('PYTHON=/no/such/python', dry=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('no usable python', result.stdout + result.stderr)

    def test_the_system_python_is_refused_without_force(self):
        result = make('PYTHON=/usr/bin/python3', dry=False)  # refused before pip runs
        self.assertNotEqual(result.returncode, 0)
        text = result.stdout + result.stderr
        self.assertIn('SYSTEM python', text)
        self.assertIn('FORCE=1', text)

    def test_the_conda_base_env_is_refused_without_force(self):
        # the interpreter running this test, reached through a link outside /usr/bin (so the system-python rule
        # does not fire first) and declared as the conda base: refused
        with tempfile.TemporaryDirectory() as tmp:
            link = Path(tmp) / 'python'
            link.symlink_to(sys.executable)
            result = make('PYTHON=' + str(link), 'CONDA_BASE=' + sys.prefix, dry=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('conda BASE', result.stdout + result.stderr)

    def test_force_lets_the_system_python_through(self):
        out = make('PYTHON=/usr/bin/python3', 'FORCE=1').stdout  # dry run: only the commands are shown
        self.assertIn('/usr/bin/python3 -m pip install -q -e .', out)


if __name__ == '__main__':
    unittest.main()
