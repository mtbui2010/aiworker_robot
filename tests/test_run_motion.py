"""MOTION=1 through run_scene.sh and the Makefile: the scene server gets it and everything listens on loopback only."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helpers next to the tests, also under -m unittest
from body_needed import needs_body  # noqa: E402
from test_run_scripts import FAKE_SERVER, free_port, run  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
KEYS = ('MOTION', 'API_HOST')


class RunSceneMotionTest(unittest.TestCase):
    def start(self, extra):
        """Run `run_scene.sh start` with fake servers; return (scene env, API arguments)."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        sim = Path(tmp.name)
        (sim / 'scenes').mkdir()
        (sim / 'scenes' / 'x.xml').write_text('<mujoco/>')
        model = sim / 'third_party' / 'robotis_mujoco_menagerie' / 'robotis_ffw'
        model.mkdir(parents=True)
        (model / 'ffw_bg2.xml').write_text('<mujoco/>')
        (sim / 'scripts').mkdir()
        dump = ('import os, pathlib\npathlib.Path(os.environ["OUT_NOTE"]).write_text('
                '" ".join(os.environ.get(k, "-") for k in %r))\n' % (KEYS,))
        (sim / 'scripts' / 'scene_server.py').write_text(dump + FAKE_SERVER)
        fake = sim / 'fake_server.py'
        fake.write_text(FAKE_SERVER)
        venv_python = sim / 'venv' / 'aiworker_venv' / 'bin' / 'python'  # notes its arguments, then serves
        venv_python.parent.mkdir(parents=True)
        venv_python.write_text('#!/bin/sh\necho "$@" > "$OUT_NOTE.api"\nexec %s %s "$@"\n' % (sys.executable, fake))
        venv_python.chmod(0o755)
        env = {'SIM_ROOT': str(sim), 'VENV_ROOT': str(sim / 'venv'), 'SCENE': 'x', 'PYTHON': sys.executable,
               'PORT': str(free_port()), 'SCENE_PORT': str(free_port()), 'OUT_NOTE': str(sim / 'note'),
               'API_HOST': '', 'MOTION': '', **extra}
        self.addCleanup(run, 'run_scene.sh', 'stop', env=env)
        result = run('run_scene.sh', 'start', env=env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return (sim / 'note').read_text().split(), (sim / 'note.api').read_text()

    def test_motion_off_binds_both_servers_to_loopback_too(self):
        scene, api = self.start({})
        self.assertEqual(scene, ['0', '127.0.0.1'])
        self.assertIn('--host 127.0.0.1', api)

    def test_motion_off_an_explicit_api_host_opens_both_servers(self):
        scene, api = self.start({'API_HOST': '0.0.0.0'})
        self.assertEqual(scene, ['0', '0.0.0.0'])
        self.assertIn('--host 0.0.0.0', api)

    def test_motion_on_binds_both_servers_to_loopback(self):
        scene, api = self.start({'MOTION': '1'})
        self.assertEqual(scene, ['1', '127.0.0.1'])
        self.assertIn('--host 127.0.0.1', api)

    def test_an_explicit_api_host_opens_the_api_but_never_the_motion_routes(self):
        scene, api = self.start({'MOTION': '1', 'API_HOST': '0.0.0.0'})
        self.assertEqual(scene, ['1', '127.0.0.1'])
        self.assertIn('--host 0.0.0.0', api)


class SceneServerHostTest(unittest.TestCase):
    def host(self, **env):
        """The bind address scene_server.py picks when started by hand with this environment."""
        import os
        import subprocess
        base = {k: v for k, v in os.environ.items() if k not in ('MOTION', 'API_HOST', 'ROBOT_BODY_DIR')}
        code = 'import sys; sys.path.insert(0, %r); import scene_server; print(scene_server.HOST)'
        done = subprocess.run([sys.executable, '-B', '-c', code % str(ROOT / 'sim' / 'scripts')], env={**base, **env},
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.split()[-1]

    def test_no_host_given_is_loopback_with_motion_on_and_off(self):
        self.assertEqual(self.host(), '127.0.0.1')
        self.assertEqual(self.host(MOTION='1'), '127.0.0.1')

    def test_a_given_host_is_taken(self):
        self.assertEqual(self.host(API_HOST='0.0.0.0'), '0.0.0.0')


@needs_body
class MakeMotionTest(unittest.TestCase):
    def start_line(self, *words, **shell):
        """The `run_scene.sh start` call of a dry `make run SIM=mujoco`."""
        import os
        import subprocess
        env = {k: v for k, v in os.environ.items() if k not in ('MOTION', 'API_HOST', 'MAKEFLAGS', 'SIM')}
        env.update(shell)
        out = subprocess.run(['make', '-n', 'run', 'SIM=mujoco', 'DOCKER=echo', *words], cwd=str(ROOT), env=env,
                             capture_output=True, text=True, timeout=60).stdout
        return next(line for line in out.splitlines() if line.endswith('run_scene.sh start'))

    def test_make_run_turns_motion_on_and_motion_0_turns_it_off(self):
        self.assertIn('-e MOTION=1', self.start_line())
        self.assertIn('-e MOTION=0', self.start_line('MOTION=0'))

    def test_the_container_gets_an_api_host_only_when_given(self):
        self.assertNotIn('API_HOST', self.start_line())  # run_scene.sh then binds loopback
        self.assertIn('-e API_HOST=0.0.0.0', self.start_line('API_HOST=0.0.0.0'))
        self.assertNotIn('API_HOST', self.start_line(API_HOST='0.0.0.0'))  # exported in the shell: not "given"


if __name__ == '__main__':
    unittest.main()
