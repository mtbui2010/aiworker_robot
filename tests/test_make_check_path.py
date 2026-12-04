"""`make check SIM=mujoco` must hand the repo and robot_body to the smoke test through PYTHONPATH."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import re
import subprocess
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


class CheckSetsPythonPath(unittest.TestCase):
    def test_the_smoke_test_gets_pythonpath(self):
        # outer make flags must not change the dry run
        env = {k: v for k, v in os.environ.items() if k not in ("MAKEFLAGS", "MFLAGS", "MAKELEVEL", "MAKEOVERRIDES")}
        out = subprocess.run(["make", "-n", "check-mujoco", "PY=python3"], cwd=REPO, env=env,
                             capture_output=True, text=True, timeout=60).stdout
        smoke = [line for line in out.splitlines() if "tests/live_smoke.py" in line]
        self.assertEqual(len(smoke), 1, out)
        self.assertRegex(smoke[0], re.compile(r"\benv PYTHONPATH=\S*" + re.escape(str(REPO))))


if __name__ == "__main__":
    unittest.main()
