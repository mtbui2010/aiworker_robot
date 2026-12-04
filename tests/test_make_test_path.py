"""`make test` runs the tests against the robot_body of ROBOT_BODY_DIR, not the one next door."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_line(body):
    """The command `make test ROBOT_BODY_DIR=<body>` would run the tests with."""
    done = subprocess.run(['env', '-u', 'MAKEFLAGS', '-u', 'MFLAGS', '-u', 'MAKELEVEL', 'make', '-n', 'test',
                           'ROBOT_BODY_DIR=%s' % body], cwd=str(ROOT), capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    return next(line for line in done.stdout.splitlines() if 'unittest discover' in line)


class MakeTestPath(unittest.TestCase):
    def test_the_given_robot_body_is_first_on_the_python_path(self):
        self.assertIn('PYTHONPATH="/tree/under_test${PYTHONPATH:+:$PYTHONPATH}"', test_line('/tree/under_test'))

    def test_the_variable_itself_does_not_leak_into_the_tests(self):
        with tempfile.TemporaryDirectory() as body:
            (Path(body) / 'robot_body').mkdir()  # a real tree: the tests find it on the python path
            self.assertIn('-u ROBOT_BODY_DIR ', test_line(body))
        # a wrong folder stays named, so that the tests say so instead of taking the one next door
        self.assertNotIn('-u ROBOT_BODY_DIR', test_line('/nonexistent'))


if __name__ == '__main__':
    unittest.main()
