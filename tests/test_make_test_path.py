"""`make test` runs the tests against the robot_body of ROBOT_BODY_DIR, not the one next door."""
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class MakeTestPath(unittest.TestCase):
    def test_the_given_robot_body_is_first_on_the_python_path(self):
        done = subprocess.run(['env', '-u', 'MAKEFLAGS', '-u', 'MFLAGS', '-u', 'MAKELEVEL', 'make', '-n', 'test',
                               'ROBOT_BODY_DIR=/tree/under_test'], cwd=str(ROOT), capture_output=True, text=True,
                              timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        run = next(line for line in done.stdout.splitlines() if 'unittest discover' in line)
        self.assertIn('PYTHONPATH="/tree/under_test${PYTHONPATH:+:$PYTHONPATH}"', run)


if __name__ == '__main__':
    unittest.main()
