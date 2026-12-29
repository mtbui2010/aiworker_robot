"""`make sim-sg2` starts the ONE motion service on the SG2 in MuJoCo (python -m aiworker_robot.real --link mujoco), on this host."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import re
import subprocess
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def dry_run(*words):
    """The lines `make -n sim-sg2 ...` would run; outer make flags must not change the dry run."""
    env = {k: v for k, v in os.environ.items() if k not in ('MAKEFLAGS', 'MFLAGS', 'MAKELEVEL', 'MAKEOVERRIDES')}
    done = subprocess.run(['make', '-n', 'sim-sg2', 'PY=python3', *words], cwd=REPO, env=env, capture_output=True,
                          text=True, timeout=60)
    return done.stdout.splitlines()


class SimSg2Target(unittest.TestCase):
    def test_it_runs_the_real_service_module_on_the_mujoco_link(self):
        lines = [line for line in dry_run() if '-m aiworker_robot.real' in line]
        self.assertEqual(len(lines), 1, lines)
        self.assertIn('--link mujoco', lines[0])
        self.assertIn('--profile ffw_sg2', lines[0])
        self.assertRegex(lines[0], re.compile(r'\benv PYTHONPATH=\S*' + re.escape(str(REPO))))  # the repo is importable

    def test_it_listens_on_loopback_and_not_on_the_ports_of_the_robot_or_the_other_sims(self):
        line = [line for line in dry_run() if '-m aiworker_robot.real' in line][0]
        self.assertIn('--host 127.0.0.1', line)
        port = int(re.search(r'--port (\d+)', line).group(1))
        self.assertNotIn(port, (21020, 22020, 21021, 21022, 22021, 22021))  # the real robot's, mujoco's, issac's

    def test_the_port_and_the_scene_can_be_chosen(self):
        line = [line for line in dry_run('SG2_PORT=9035', 'SG2_SCENE=bin_sorting') if '-m aiworker_robot.real' in line][0]
        self.assertIn('--port 9035', line)
        self.assertIn('--scene bin_sorting', line)


if __name__ == '__main__':
    unittest.main()
