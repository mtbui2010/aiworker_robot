"""sim/scripts/setup_api.sh and run_scene.sh run the scene server AND the API, without docker, with fake servers.

The scripts are run with SIM_ROOT / AIWORKER_CODE pointing at a temp folder, so nothing real is started or installed.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))  # the helper next to the tests
from body_needed import body_folder  # noqa: E402


def _can_make_venv():
    """True when `python3 -m venv` works here (Debian needs the python3-venv package)."""
    probe = subprocess.run(['python3', '-c', 'import ensurepip'], capture_output=True)  # same python the script uses
    return probe.returncode == 0


SCRIPTS = Path(__file__).resolve().parents[1] / 'sim' / 'scripts'
FAKE_SERVER = '''import http.server, sys
port = int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else int(__import__("os").environ["PORT"])
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = b'{"ok": true}'
        self.send_response(200); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def log_message(self, *a): pass
http.server.ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
'''


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def port_open(port):
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(('127.0.0.1', port)) == 0


def shared_lifecycle():
    """run_scene.sh sources robot_body's sim_proc.sh. The tests give it fake container paths, so name the real file."""
    body = body_folder()
    return {'SIM_PROC_SH': str(body / 'mk' / 'sh' / 'sim_proc.sh')} if body else {}


def run(script, *args, env=None):
    return subprocess.run(['bash', str(SCRIPTS / script), *args], capture_output=True, text=True,
                          env=dict(os.environ, **shared_lifecycle(), **(env or {})), timeout=120)


class SetupApiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.sim = Path(self.tmp.name) / 'sim'
        self.code = Path(self.tmp.name) / 'parent'  # stands for /aiworker_parent
        self.sim.mkdir()
        for repo in ('robot_agent', 'embodiplan', 'aiworker_robot', 'robot_body'):
            (self.code / repo).mkdir(parents=True)
        self.env = {'SIM_ROOT': str(self.sim), 'VENV_ROOT': str(self.sim / 'venv'), 'AIWORKER_CODE': str(self.code), 'API_PIP': ''}  # '' = no pip, no network

    def test_check_reports_a_missing_venv(self):
        result = run('setup_api.sh', 'check', env=self.env)
        self.assertEqual(result.returncode, 1)
        self.assertIn('setup_api.sh setup', result.stdout)

    @unittest.skipUnless(_can_make_venv(), 'host python3 has no ensurepip (apt install python3-venv)')  # environment, not code
    def test_setup_links_the_four_repos_with_a_pth_file_and_writes_nothing_into_them(self):
        result = run('setup_api.sh', 'setup', env=self.env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        pth = list((self.sim / 'venv' / 'aiworker_venv').glob('lib/python*/site-packages/aiworker_code.pth'))
        self.assertEqual(len(pth), 1)
        lines = pth[0].read_text().split()
        self.assertEqual(sorted(Path(l).name for l in lines), ['aiworker_robot', 'embodiplan', 'robot_agent', 'robot_body'])
        for repo in self.code.iterdir():
            self.assertEqual(list(repo.iterdir()), [], 'nothing may be written into the code folders (no pip -e)')

    def test_setup_twice_is_idempotent_and_check_then_passes(self):
        run('setup_api.sh', 'setup', env=self.env)
        again = run('setup_api.sh', 'setup', env=self.env)
        self.assertEqual(again.returncode, 0)
        self.assertEqual(run('setup_api.sh', 'check', env=self.env).returncode, 0)

    def test_a_missing_repo_is_named(self):
        (self.code / 'embodiplan').rmdir()
        result = run('setup_api.sh', 'setup', env=self.env)
        self.assertIn('embodiplan', result.stdout + result.stderr)


class SetupMujocoTest(unittest.TestCase):
    """mujoco_venv: made by setup_mujoco.sh under VENV_ROOT; the pip list is install_pkgs.sh's (called, not copied)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.env = {'VENV_ROOT': self.tmp.name, 'ROS_DISTRO': 'jazzy', 'MUJOCO_IMPORTS': 'json'}  # json: always importable, no pip needed

    def test_check_reports_a_missing_venv_with_the_fix(self):
        result = run('setup_mujoco.sh', 'check', env=self.env)
        self.assertEqual(result.returncode, 1)
        self.assertIn('setup_mujoco.sh setup', result.stdout)

    @unittest.skipUnless(_can_make_venv(), 'host python3 has no ensurepip (apt install python3-venv)')  # environment, not code
    def test_setup_makes_the_venv_with_system_packages_visible_and_is_idempotent(self):
        result = run('setup_mujoco.sh', 'setup', env=self.env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        cfg = (Path(self.tmp.name) / 'mujoco_venv' / 'pyvenv.cfg').read_text()
        self.assertIn('include-system-site-packages = true', cfg)  # rclpy of the image is seen
        self.assertEqual(run('setup_mujoco.sh', 'setup', env=self.env).returncode, 0)
        self.assertEqual(run('setup_mujoco.sh', 'check', env=self.env).returncode, 0)

    def test_the_pip_list_is_not_in_the_script(self):
        text = (SCRIPTS / 'setup_mujoco.sh').read_text()
        self.assertIn('install_pkgs.sh', text)
        self.assertNotIn('-m pip', text)  # no pip call of its own
        self.assertNotIn('trimesh>=', text)


class RunSceneTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.sim = Path(self.tmp.name)
        (self.sim / 'scenes').mkdir()
        (self.sim / 'scenes' / 'x.xml').write_text('<mujoco/>')
        model = self.sim / 'third_party' / 'robotis_mujoco_menagerie' / 'robotis_ffw'
        model.mkdir(parents=True)
        (model / 'ffw_bg2.xml').write_text('<mujoco/>')
        (self.sim / 'scripts').mkdir()
        (self.sim / 'scripts' / 'scene_server.py').write_text(FAKE_SERVER)  # a scene server that only answers GET
        self.fake = self.sim / 'fake_server.py'
        self.fake.write_text(FAKE_SERVER)
        self.scene_port, self.api_port = free_port(), free_port()
        self.env = {'SIM_ROOT': str(self.sim), 'VENV_ROOT': str(self.sim / 'venv'), 'SCENE': 'x', 'PORT': str(self.api_port), 'SCENE_PORT': str(self.scene_port),
                    'PYTHON': sys.executable, 'API_HOST': '127.0.0.1'}
        self.addCleanup(run, 'run_scene.sh', 'stop', env=self.env)

    def make_venv(self):
        """A fake API venv: its python runs the fake server on --port whatever else is on the command line."""
        venv_python = self.sim / 'venv' / 'aiworker_venv' / 'bin' / 'python'
        venv_python.parent.mkdir(parents=True)
        venv_python.write_text('#!/bin/sh\nexec %s %s "$@"\n' % (sys.executable, self.fake))
        venv_python.chmod(0o755)

    def test_start_runs_scene_and_api_and_stop_ends_both(self):
        self.make_venv()
        result = run('run_scene.sh', 'start', env=self.env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(port_open(self.scene_port) and port_open(self.api_port))
        out = self.sim / 'out'
        self.assertTrue((out / ('scene_%d.pid' % self.scene_port)).exists())  # pid files are per port
        self.assertTrue((out / ('api_%d.pid' % self.api_port)).exists())
        self.assertEqual(run('run_scene.sh', 'status', env=self.env).returncode, 0)
        run('run_scene.sh', 'stop', env=self.env)
        time.sleep(0.5)
        self.assertFalse(port_open(self.scene_port) or port_open(self.api_port))
        self.assertFalse(list(out.glob('*.pid')))

    def leave_an_old_scene_server_on_the_api_port(self):
        """What the first version did: a scene server on PORT, its pid file named scene_<PORT>.pid (the API did not exist yet)."""
        out = self.sim / 'out'
        out.mkdir(exist_ok=True)
        proc = subprocess.Popen([sys.executable, str(self.fake), '--port', str(self.api_port)])
        self.addCleanup(proc.kill)
        (out / ('scene_%d.pid' % self.api_port)).write_text(str(proc.pid))
        for _ in range(40):  # wait until it listens
            if port_open(self.api_port):
                break
            time.sleep(0.1)
        self.assertTrue(port_open(self.api_port))
        return proc

    def test_stop_ends_a_scene_server_left_on_the_api_port_by_the_old_version(self):
        self.make_venv()
        self.leave_an_old_scene_server_on_the_api_port()
        run('run_scene.sh', 'stop', env=self.env)
        time.sleep(0.5)
        self.assertFalse(port_open(self.api_port), 'the old scene server still holds the port the API needs')
        self.assertFalse((self.sim / 'out' / ('scene_%d.pid' % self.api_port)).exists())

    def test_start_after_an_upgrade_frees_the_api_port_and_starts_both(self):
        self.make_venv()
        old = self.leave_an_old_scene_server_on_the_api_port()
        result = run('run_scene.sh', 'start', env=self.env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(port_open(self.scene_port) and port_open(self.api_port))
        self.assertIsNotNone(old.poll(), 'the old scene server must be gone: the new API process owns the port now')

    def test_start_without_the_api_venv_refuses_and_starts_nothing(self):
        result = run('run_scene.sh', 'start', env=self.env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('setup_api.sh', result.stderr)
        self.assertFalse(port_open(self.scene_port))

    def test_the_scene_server_finds_the_aiworker_robot_package_for_its_cameras(self):
        """mujoco_venv holds no repo: the camera publisher imports aiworker_robot through PYTHONPATH (the parent mount's repo folder)."""
        self.make_venv()
        note = self.sim / 'pythonpath.txt'
        dump = 'import os, pathlib\npathlib.Path(%r).write_text(os.environ.get("PYTHONPATH", ""))\n' % str(note)
        (self.sim / 'scripts' / 'scene_server.py').write_text(dump + FAKE_SERVER)
        result = run('run_scene.sh', 'start', env=dict(self.env, AIWORKER_CODE='/some/parent'))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('/some/parent/aiworker_robot', note.read_text().split(':'))

    def test_the_api_loads_the_robot_body_named_for_both_servers(self):
        """The skills and the e-stop hook import robot_body: without it on the path the API has neither."""
        note = self.sim / 'api_pythonpath.txt'
        self.make_venv()
        venv_python = self.sim / 'venv' / 'aiworker_venv' / 'bin' / 'python'
        venv_python.write_text('#!/bin/sh\nprintf %%s "$PYTHONPATH" > %s\nexec %s %s "$@"\n'
                               % (note, sys.executable, self.fake))
        result = run('run_scene.sh', 'start', env=dict(self.env, ROBOT_BODY_DIR='/some/body'))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('/some/body', note.read_text().split(':'))

    def test_the_scene_server_runs_with_mujoco_venv_and_refuses_without_it(self):
        self.make_venv()
        env = {k: v for k, v in self.env.items() if k != 'PYTHON'}  # no override: the default interpreter is mujoco_venv's
        refused = run('run_scene.sh', 'start', env=env)
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn('make install SIM=mujoco', refused.stderr)
        self.assertFalse(port_open(self.scene_port) or port_open(self.api_port), 'nothing starts when a venv is missing')
        mujoco_python = self.sim / 'venv' / 'mujoco_venv' / 'bin' / 'python'
        mujoco_python.parent.mkdir(parents=True)
        mujoco_python.write_text('#!/bin/sh\nexec %s "$@"\n' % sys.executable)  # stands for the venv python
        mujoco_python.chmod(0o755)
        started = run('run_scene.sh', 'start', env=env)
        self.assertEqual(started.returncode, 0, started.stdout + started.stderr)
        self.assertTrue(port_open(self.scene_port) and port_open(self.api_port))

    def hold_port(self, port):
        """A foreign process (not ours: no pid file) that listens on port and answers GET, like a live service."""
        holder = subprocess.Popen([sys.executable, str(self.fake)], env=dict(os.environ, PORT=str(port)))
        self.addCleanup(holder.wait)
        self.addCleanup(holder.terminate)
        for _ in range(50):  # wait until it listens
            if port_open(port):
                break
            time.sleep(0.1)
        return holder

    def test_start_refuses_when_a_foreign_process_holds_the_scene_port(self):
        self.make_venv()
        holder = self.hold_port(self.scene_port)
        result = run('run_scene.sh', 'start', env=self.env)
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)  # its own server cannot bind: not "started"
        self.assertIn(str(self.scene_port), result.stderr)
        self.assertIsNone(holder.poll())  # the foreign process is left alive
        run('run_scene.sh', 'stop', env=self.env)
        self.assertIsNone(holder.poll())  # stop does not kill it either (only pid files)
        self.assertFalse(list((self.sim / 'out').glob('*.pid')))

    def test_start_refuses_when_a_foreign_process_holds_the_api_port_and_leaves_no_half_start(self):
        self.make_venv()
        holder = self.hold_port(self.api_port)
        result = run('run_scene.sh', 'start', env=self.env)
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(str(self.api_port), result.stderr)
        self.assertIsNone(holder.poll())
        time.sleep(0.5)
        self.assertFalse(port_open(self.scene_port))  # the scene server it had started is stopped again
        self.assertFalse(list((self.sim / 'out').glob('*.pid')))

    def test_api_zero_runs_the_scene_server_alone_on_port(self):
        env = dict(self.env, API='0')
        env.pop('SCENE_PORT')
        result = run('run_scene.sh', 'start', env=env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(port_open(self.api_port))  # PORT is then the scene server's port, as before
        self.assertFalse(list((self.sim / 'out').glob('api_*.pid')))

    def test_start_without_port_is_refused_not_defaulted(self):
        env = dict(self.env)
        env.pop('PORT')  # the Makefile gives PORT (robot_body registry); the script holds no port number of its own
        result = run('run_scene.sh', 'start', env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('PORT', result.stdout + result.stderr)
        self.assertFalse(port_open(self.scene_port))  # nothing was started

    def test_logs_names_both_logs(self):
        self.make_venv()
        run('run_scene.sh', 'start', env=self.env)
        out = run('run_scene.sh', 'logs', env=self.env).stdout
        self.assertIn('scene_%d.log' % self.scene_port, out)
        self.assertIn('api_%d.log' % self.api_port, out)


if __name__ == '__main__':
    unittest.main()


class RunSceneFindsRobotBodyTest(unittest.TestCase):
    """The scene server runs in the container, where robot_body is only the read-only parent folder: run_scene.sh must say where."""

    def _scene_server_env(self, extra):
        with tempfile.TemporaryDirectory() as tmp:
            sim = Path(tmp) / 'sim'
            (sim / 'scripts').mkdir(parents=True)
            (sim / 'scenes').mkdir()
            (sim / 'scenes' / 'x.xml').write_text('<mujoco/>')
            model = sim / 'third_party' / 'robotis_mujoco_menagerie' / 'robotis_ffw'
            model.mkdir(parents=True)
            (model / 'ffw_bg2.xml').write_text('<mujoco/>')
            # a stand-in scene server that writes the ROBOT_BODY_DIR it was started with, then serves /health
            (sim / 'scripts' / 'scene_server.py').write_text(
                'import os, pathlib\npathlib.Path(os.environ["OUT_NOTE"]).write_text(os.environ.get("ROBOT_BODY_DIR", ""))\n'
                + FAKE_SERVER)
            note = Path(tmp) / 'note.txt'
            env = {'SIM_ROOT': str(sim), 'SCENE': 'x', 'PYTHON': sys.executable, 'API': '0', 'API_HOST': '127.0.0.1',
                   'PORT': str(free_port()), 'OUT_NOTE': str(note), 'AIWORKER_CODE': '/parent', **extra}
            try:
                run('run_scene.sh', 'start', env=env)
                return note.read_text() if note.exists() else None
            finally:
                run('run_scene.sh', 'stop', env=env)

    def test_robot_body_defaults_to_the_parent_folder_mount(self):
        self.assertEqual(self._scene_server_env({}), '/parent/robot_body')

    def test_an_explicit_robot_body_dir_wins(self):
        self.assertEqual(self._scene_server_env({'ROBOT_BODY_DIR': '/elsewhere'}), '/elsewhere')


class RunSceneRosEnvTest(unittest.TestCase):
    """Both servers get the ROS environment: the release's setup.bash sourced, the sim's domain and RMW (not kcare's)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.sim = root / 'sim'
        (self.sim / 'scripts').mkdir(parents=True)
        (self.sim / 'scenes').mkdir()
        (self.sim / 'scenes' / 'x.xml').write_text('<mujoco/>')
        model = self.sim / 'third_party' / 'robotis_mujoco_menagerie' / 'robotis_ffw'
        model.mkdir(parents=True)
        (model / 'ffw_bg2.xml').write_text('<mujoco/>')
        release = self.sim / 'docker' / 'ros'  # the release file the script reads the domain and RMW from
        release.mkdir(parents=True)
        (release / 'humble.env').write_text('RUN_DOMAIN_ID=77\nRMW_IMPLEMENTATION=rmw_fake\n')
        self.setup_bash = root / 'ros_setup.bash'  # stands for /opt/ros/humble/setup.bash
        self.setup_bash.write_text('export FAKE_ROS_SOURCED=yes\n')
        self.note = root / 'note'
        dump = 'import os, pathlib\npathlib.Path(os.environ["OUT_NOTE"] + ".scene").write_text(" ".join(os.environ.get(k, "-") for k in %r))\n'
        self.keys = ('FAKE_ROS_SOURCED', 'ROS_DOMAIN_ID', 'RMW_IMPLEMENTATION')
        (self.sim / 'scripts' / 'scene_server.py').write_text(dump % (self.keys,) + FAKE_SERVER)
        fake = self.sim / 'fake_server.py'
        fake.write_text(FAKE_SERVER)
        venv_python = self.sim / 'venv' / 'aiworker_venv' / 'bin' / 'python'  # writes its env, then acts as the API server
        venv_python.parent.mkdir(parents=True)
        venv_python.write_text('#!/bin/sh\necho "$FAKE_ROS_SOURCED $ROS_DOMAIN_ID $RMW_IMPLEMENTATION" > "$OUT_NOTE.api"\n'
                               'exec %s %s "$@"\n' % (sys.executable, fake))
        venv_python.chmod(0o755)
        self.env = {'SIM_ROOT': str(self.sim), 'VENV_ROOT': str(self.sim / 'venv'), 'SCENE': 'x', 'PYTHON': sys.executable, 'API_HOST': '127.0.0.1',
                    'PORT': str(free_port()), 'SCENE_PORT': str(free_port()), 'OUT_NOTE': str(self.note),
                    'ROS_DISTRO': 'humble', 'ROS_SETUP': str(self.setup_bash), 'ROS_DOMAIN_ID': '', 'RMW_IMPLEMENTATION': '',
                    'FAKE_ROS_SOURCED': ''}
        self.addCleanup(run, 'run_scene.sh', 'stop', env=self.env)

    def start_and_read(self, **extra):
        env = dict(self.env, **extra)
        result = run('run_scene.sh', 'start', env=env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return {who: Path('%s.%s' % (self.note, who)).read_text().split() for who in ('scene', 'api')}

    def test_both_servers_get_the_sourced_ros_and_the_domain_and_rmw_of_the_release_file(self):
        seen = self.start_and_read()
        self.assertEqual(seen['api'], ['yes', '77', 'rmw_fake'])
        self.assertEqual(seen['scene'], ['yes', '77', 'rmw_fake'])

    def test_an_explicit_domain_wins_over_the_release_file(self):
        seen = self.start_and_read(ROS_DOMAIN_ID='88')
        self.assertEqual(seen['api'][1], '88')
        self.assertEqual(seen['scene'][1], '88')

    def test_without_a_ros_install_both_still_start(self):
        seen = self.start_and_read(ROS_SETUP=str(self.setup_bash) + '.missing')
        self.assertNotEqual(seen['api'][0], 'yes')  # nothing sourced: HTTP only, as before
        self.assertTrue(port_open(int(self.env['SCENE_PORT'])) and port_open(int(self.env['PORT'])))
