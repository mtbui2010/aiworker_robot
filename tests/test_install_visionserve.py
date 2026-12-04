"""The visionserve client a vision find calls is part of the robot software's install."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import subprocess
import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / 'sim' / 'scripts'


class VisionserveClientTest(unittest.TestCase):
    def test_the_robot_packages_include_the_client(self):
        done = subprocess.run(['bash', str(SCRIPTS / 'install_pkgs.sh'), 'robot', sys.executable],
                              env=dict(os.environ, DRY_RUN='1'), capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn('visionserve', done.stdout)

    def test_a_venv_made_before_gets_the_client_at_the_next_setup(self):
        text = (SCRIPTS / 'setup_api.sh').read_text()
        imports = next(line for line in text.splitlines() if line.startswith('IMPORTS='))
        self.assertIn('visionserve', imports)  # setup installs the list when one of these does not import


if __name__ == '__main__':
    unittest.main()
