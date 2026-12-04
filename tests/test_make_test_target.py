"""`make test` must not hand its own command-line settings (AUTO_INSTALL=0) to the tests that run make themselves."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class MakeTestTarget(unittest.TestCase):
    def test_test_recipe_unsets_auto_install(self):
        env = {k: v for k, v in os.environ.items() if k not in ('MAKELEVEL', 'MAKEFLAGS', 'MFLAGS')}
        out = subprocess.run(['make', '-n', '--no-print-directory', 'test', 'AUTO_INSTALL=0'],
                             cwd=ROOT, capture_output=True, text=True, env=env).stdout
        self.assertIn('-u AUTO_INSTALL', out)  # else the inner `make -n run` tests see AUTO_INSTALL=0 and fail


if __name__ == '__main__':
    unittest.main()
