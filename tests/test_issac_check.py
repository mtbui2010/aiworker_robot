"""`make check SIM=issac` never stops the live Isaac service: a busy GPU is a refusal.

The recipes really run, with a fake docker that only records its calls and a fake nvidia-smi.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))  # helpers next to the tests
from body_needed import body_folder, needs_body  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CLEAN = ('MAKELEVEL', 'MAKEFLAGS', 'MFLAGS', 'AUTO_INSTALL', 'GPU_SHARE', 'ROS_DISTRO', 'SIM', 'PORT')
LIVE = '4242, /venv/issac_venv/bin/python'  # what nvidia-smi lists while the live service runs


@needs_body
class CheckLeavesTheLiveService(unittest.TestCase):
    def check(self, listed):
        """`make check SIM=issac` with `listed` on the GPU; (result, the docker calls, the port-guard calls)."""
        env = {k: v for k, v in os.environ.items() if k not in CLEAN and not k.startswith('ISSAC_')}
        with tempfile.TemporaryDirectory() as folder:
            docker_log, port_log = Path(folder) / 'docker.log', Path(folder) / 'port.log'
            tools = {'docker': 'echo "$*" >> %s\n[ "$1" = container ] && echo running\nexit 0\n' % docker_log,
                     'nvidia-smi': 'echo "%s"\n' % listed,
                     'port-ask': 'echo "$*" >> %s\n' % port_log}  # stands for the "may I kill it?" tool
            for name, body in tools.items():
                (Path(folder) / name).write_text('#!/bin/bash\n' + body)
                (Path(folder) / name).chmod(0o755)
            done = subprocess.run(
                ['make', '--no-print-directory', 'check', 'SIM=issac', 'AUTO_INSTALL=0', 'RUN_VERDICT=0',
                 'DOCKER=%s/docker' % folder, 'NVIDIA_SMI=%s/nvidia-smi' % folder,
                 'SIM_PORT_ASK=%s/port-ask' % folder, 'ROBOT_BODY_DIR=%s' % body_folder()],
                cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
            read = lambda path: path.read_text() if path.exists() else ''
            return done, read(docker_log), read(port_log)

    def test_a_busy_gpu_is_refused_and_the_live_service_is_left_running(self):
        done, docker, port = self.check(LIVE)
        said = done.stdout + done.stderr
        self.assertNotEqual(done.returncode, 0, said)
        self.assertIn('FAILED aiworker issac', said)
        self.assertIn('make terminate-issac', said)  # how to free it, if the owner wants that
        self.assertNotIn('run_scene.sh', docker)  # the live service was not touched
        self.assertNotIn('issac_view.py --out', docker)  # and no view was started
        self.assertEqual(port, '')

    def test_a_free_gpu_starts_the_view_without_touching_the_live_service_or_its_ports(self):
        done, docker, port = self.check('')
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn('issac_view.py --out', docker)
        self.assertNotIn('run_scene.sh', docker)
        self.assertEqual(port, '')  # the view has no port: the API's is not asked for

    def test_the_first_check_records_the_view_pid_before_its_folder_existed(self):
        env = {k: v for k, v in os.environ.items() if k not in CLEAN and not k.startswith('ISSAC_')}
        with tempfile.TemporaryDirectory() as folder:
            # this fake docker really runs the one command that starts the view (a short sleep stands in)
            docker = Path(folder) / 'docker'
            docker.write_text('#!/bin/bash\n[ "$1" = container ] && echo running\nlast="${@: -1}"\n'
                              'case "$last" in *view.pid*"sleep 2"*|*"sleep 2"*view.pid*) bash -c "$last"; exit;; esac\n')
            nvidia = Path(folder) / 'nvidia-smi'
            nvidia.write_text('#!/bin/bash\n')
            docker.chmod(0o755)
            nvidia.chmod(0o755)
            done = subprocess.run(
                ['make', '--no-print-directory', 'check', 'SIM=issac', 'AUTO_INSTALL=0', 'RUN_VERDICT=0',
                 'DOCKER=%s' % docker, 'NVIDIA_SMI=%s' % nvidia, 'ISSAC_CMD=sleep 2',
                 'ISSAC_RUN_OUT=%s/run' % folder, 'BOX_CHECKOUT_IN=%s' % ROOT,
                 'ROBOT_BODY_DIR=%s' % body_folder()],
                cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            pid_file = Path(folder) / 'run' / 'view' / 'view.pid'
            self.assertTrue(pid_file.exists(), done.stdout + done.stderr)
            self.assertTrue(pid_file.read_text().strip().isdigit())

    def test_an_old_view_is_stopped_before_the_gpu_is_looked_at(self):
        env = {k: v for k, v in os.environ.items() if k not in CLEAN and not k.startswith('ISSAC_')}
        out = subprocess.run(['make', '--no-print-directory', '-n', 'check', 'SIM=issac', 'DOCKER=echo',
                              'RUN_VERDICT=0', 'ROBOT_BODY_DIR=%s' % body_folder()],
                             cwd=ROOT, env=env, capture_output=True, text=True, timeout=120).stdout
        self.assertLess(out.index('view.pid'), out.index('gpu_free.sh'))
        self.assertLess(out.index('gpu_free.sh'), out.index('ensure-issac'))  # nothing installed first
        self.assertNotIn('run_scene.sh', out)


if __name__ == '__main__':
    unittest.main()
