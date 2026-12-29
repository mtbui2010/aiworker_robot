"""`make run` ends with RUNNING or FAILED (robot_body mk/run_verdict.mk); real make, a fake docker, short-lived listeners."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import signal
import socket
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helpers next to the tests, also under -m unittest
from body_needed import needs_body  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]

# what the fake docker does: FAKE=ok starts listeners on `scene start`; the Isaac view writes its files into FAKE_SIM (= /sim)
FAKE_DOCKER = """
#!%(python)s
import os, subprocess, sys
args = sys.argv[1:]
fake, sim = os.environ['FAKE'], os.environ['FAKE_SIM']
line = ' '.join(args)


def background(command, pid_name):
    child = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    open(os.path.join(sim, pid_name), 'w').write(str(child.pid))
    # every start is also listed: a test that runs make twice overwrites the file above
    open(os.path.join(sim, 'all.pids'), 'a').write('%%d\\n' %% child.pid)
    return child


if args[:2] == ['container', 'inspect']:
    # a ready container: running, the release's image, the mounts of this checkout (the shared stale-mount check)
    if 'robot_body.config' in line:
        pass
    elif '.Config.Image' in line:
        print('aiworker:' + args[-1].rsplit('_', 1)[1])
    elif '"/workdir/' in line:
        print(os.environ['FAKE_REPO'])
    elif '"/workdir"' in line:
        print(os.environ['FAKE_PARENT'])
    else:
        print('running')
elif 'run_scene.sh start' in line and fake == 'ok':
    for name in ('PORT', 'SCENE_PORT'):
        port = [a for a in args if a.startswith(name + '=')][0].split('=')[1]
        background([sys.executable, '-m', 'http.server', port, '--bind', '127.0.0.1'], name)
elif 'run_scene.sh start' in line and fake == 'refuse':
    sys.exit('API environment missing: run make install SIM=mujoco')
elif 'setsid nohup' in line:  # the Isaac view is launched
    view = sim + '/run/view'  # ISSAC_RUN_OUT=<FAKE_SIM>/run, as the test gives it
    os.makedirs(view, exist_ok=True)
    eula = os.environ.get('OMNI_KIT_ACCEPT_EULA', '')
    child = background(['sleep', '30' if fake == 'ok' else '0'], 'view')
    pid_file = view + '/view.pid'
    open(pid_file, 'w').write(str(child.pid))
    os.utime(pid_file, (1000, 1000))
    said = 'stepped 200 frames: done' if fake == 'ok' else 'EULA not accepted. Set OMNI_KIT_ACCEPT_EULA=YES'
    open(view + '/view.log', 'w').write('eula=%%s\\n%%s\\n' %% (eula, said))
    if fake == 'ok':
        open(view + '/view.json', 'w').write('{"joints": {}}')
    else:
        child.wait()
elif args[0] == 'exec' and 'view.json' in line and '-c' in args:  # the readiness probe of the view
    at = args.index('-c')
    sys.exit(subprocess.call(['bash', '-c', args[at + 1]] + args[at + 2:]))
"""


def main_checkout():
    """The checkout the container mounts writable (a worktree's main one)."""
    done = subprocess.run(['git', '-C', str(ROOT), 'rev-parse', '--path-format=absolute', '--git-common-dir'],
                          capture_output=True, text=True)
    return Path(done.stdout.strip()).parent if done.returncode == 0 else ROOT


def free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


@needs_body
class RunVerdictTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.sim = Path(tmp.name)
        self.docker = self.sim / 'docker'
        self.docker.write_text(textwrap.dedent(FAKE_DOCKER).lstrip() % {'python': sys.executable})
        self.docker.chmod(0o755)
        self.addCleanup(self.stop_children)

    def stop_children(self):
        listed = self.sim / 'all.pids'
        for pid in listed.read_text().split() if listed.exists() else []:
            try:
                os.kill(int(pid), signal.SIGTERM)  # only our own short-lived processes
            except ProcessLookupError:
                pass

    def run_make(self, fake, *words):
        """(exit code, output, the last line that is not make's own error line)."""
        skip = ('MAKEFLAGS', 'MAKELEVEL', 'ROBOT_RUN_SPEC', 'SIM', 'MOTION', 'API_HOST', 'RUN_VERDICT', 'OMNI_KIT_ACCEPT_EULA')
        env = {k: v for k, v in os.environ.items() if k not in skip}
        parent = next((w.split('=', 1)[1] for w in words if w.startswith('BOX_WORKDIR=')), str(self.sim))
        env.update(FAKE=fake, FAKE_SIM=str(self.sim), FAKE_REPO=str(main_checkout()), FAKE_PARENT=parent)
        command = ['make', *words, 'DOCKER=' + str(self.docker), 'AUTO_INSTALL=0', 'PY=' + sys.executable,
                   *([] if any(w.startswith('BOX_WORKDIR=') for w in words) else ['BOX_WORKDIR=' + str(self.sim), 'BOX_FOLDERS=']),
                   'RUN_VERDICT_LOG_DIR=' + str(self.sim / 'logs')]
        done = subprocess.run(command, cwd=str(ROOT), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              text=True, timeout=90)
        lines = [x for x in done.stdout.splitlines() if x.strip() and not x.startswith('make: ***')]
        return done.returncode, done.stdout, lines[-1]

    def mujoco(self, fake, *words):
        self.ports = free_port(), free_port()
        return self.run_make(fake, 'run', 'SIM=mujoco', 'PORT=%d' % self.ports[0], 'SCENE_PORT=%d' % self.ports[1], *words)

    def test_mujoco_running_names_both_ports_and_the_stop_command(self):
        code, output, last = self.mujoco('ok')
        self.assertEqual(code, 0, output)
        self.assertTrue(last.startswith('RUNNING aiworker mujoco: API http://127.0.0.1:%d, scene http://127.0.0.1:%d' % self.ports), output)
        self.assertIn('motion on (loopback only)', last)
        self.assertIn('stop: make terminate-mujoco', last)

    def test_mujoco_motion_off_is_loopback_only_unless_a_host_is_given(self):
        _, output, last = self.mujoco('ok', 'MOTION=0')
        self.assertIn('motion off (loopback only)', last, output)
        _, output, last = self.mujoco('ok', 'MOTION=0', 'API_HOST=0.0.0.0')
        self.assertIn('motion off (also on the network)', last, output)

    def test_mujoco_with_nothing_listening_fails(self):
        code, output, last = self.mujoco('silent', 'RUN_VERDICT_TIMEOUT=1')
        self.assertNotEqual(code, 0, output)
        self.assertTrue(last.startswith('FAILED aiworker mujoco: '), output)
        self.assertNotIn('RUNNING', output)

    def test_mujoco_start_that_refuses_gives_its_reason(self):
        code, output, last = self.mujoco('refuse')
        self.assertNotEqual(code, 0, output)
        self.assertIn('API environment missing', last)

    def test_the_real_robot_without_a_launcher_fails_with_the_reason(self):
        # changed 2026-12-08 (owner): the real robot has a launcher (mk/real.mk); with the fake docker nothing starts, so nothing answers
        ports = free_port(), free_port()  # never the real 21020 / 22020
        code, output, last = self.run_make('ok', 'run', 'PORT=%d' % ports[0], 'REAL_SERVICE_PORT=%d' % ports[1], 'RUN_VERDICT_TIMEOUT=1')
        self.assertNotEqual(code, 0, output)
        self.assertTrue(last.startswith('FAILED aiworker real: '), output)
        self.assertNotIn('no launcher', last)
        self.assertNotIn('RUNNING', output)

    def issac(self, fake, *words):
        return self.run_make(fake, 'check', 'SIM=issac', 'ROS_DISTRO=jazzy', 'PORT=%d' % free_port(),
                             'ISSAC_RUN_OUT=%s' % (self.sim / 'run'), *words)

    def issac_run(self, fake, *words):
        self.ports = free_port(), free_port()
        return self.run_make(fake, 'run', 'SIM=issac', 'ROS_DISTRO=jazzy', 'PORT=%d' % self.ports[0], 'SCENE_PORT=%d' % self.ports[1],
                             'NVIDIA_SMI=true',  # `true` lists no process: the GPU is free
                             # the live service runs this checkout, so the mounted folder must be the one that holds it
                             'BOX_WORKDIR=%s' % ROOT.parent, *words)

    def test_run_issac_is_running_once_the_api_and_the_scene_server_answer(self):
        code, output, _ = self.issac_run('ok')
        self.assertEqual(code, 0, output)
        # the who-may-command lines may follow the verdict, as after SIM=mujoco
        running = [x for x in output.splitlines() if x.startswith('RUNNING ')]
        self.assertEqual(len(running), 1, output)
        self.assertTrue(running[0].startswith('RUNNING aiworker issac: API http://127.0.0.1:%d, scene http://127.0.0.1:%d' % self.ports), output)
        self.assertIn('stop: make terminate-issac', running[0])
        self.assertNotIn('FAILED', output)

    def test_run_issac_with_nothing_listening_fails(self):
        code, output, last = self.issac_run('silent', 'RUN_VERDICT_TIMEOUT=1')
        self.assertNotEqual(code, 0, output)
        self.assertTrue(last.startswith('FAILED aiworker issac: '), output)

    def test_run_issac_does_not_start_beside_another_gpu_process(self):
        tool = self.sim / 'smi'
        tool.write_text('#!/bin/sh\necho "7, /venv/issac_venv/bin/python"\n')
        tool.chmod(0o755)
        code, output, last = self.issac_run('ok', 'NVIDIA_SMI=%s' % tool)
        self.assertNotEqual(code, 0, output)
        self.assertTrue(last.startswith('FAILED aiworker issac: '), output)
        self.assertIn('another compute process uses the GPU', output)
        self.assertFalse((self.sim / 'all.pids').exists())  # no server was started

    def test_a_skeleton_variant_is_refused_before_anything_is_touched(self):
        for robot in ('ffw_sg2_pi05', 'ffw_sh5'):  # D1: ffw_sg2 is supported (the default robot) and is no longer in this list
            code, output, last = self.mujoco('ok', 'ROBOT=%s' % robot)
            self.assertNotEqual(code, 0, output)
            self.assertTrue(last.startswith('FAILED aiworker mujoco: '), output)
            self.assertIn('skeleton', last)
            self.assertEqual(sorted(path.name for path in self.sim.iterdir()), ['docker', 'logs'])  # nothing started

    def test_issac_view_that_finished_says_it_is_view_only(self):
        code, output, last = self.issac('ok')
        self.assertEqual(code, 0, output)
        self.assertTrue(last.startswith('FINISHED aiworker issac: '), output)  # a one-shot: it is not running afterwards
        self.assertIn('view only (no API, no control, no port)', last)
        self.assertIn('stop: make terminate-issac', last)
        self.assertIn('eula=YES', (self.sim / 'run' / 'view' / 'view.log').read_text())  # the owner's default

    def test_issac_view_that_dies_at_once_fails_with_its_last_log_line(self):
        code, output, last = self.issac('die')
        self.assertNotEqual(code, 0, output)
        self.assertTrue(last.startswith('FAILED aiworker issac: '), output)
        self.assertIn('EULA not accepted', last)
        self.assertIn('/run/view/view.log', last)

    def test_the_eula_can_be_switched_off_and_then_nothing_starts(self):
        code, output, last = self.issac('ok', 'OMNI_KIT_ACCEPT_EULA=NO')
        self.assertNotEqual(code, 0, output)
        self.assertIn('EULA', last)
        self.assertFalse((self.sim / 'run').exists())


if __name__ == '__main__':
    unittest.main()
