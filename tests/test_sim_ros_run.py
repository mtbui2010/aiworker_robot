"""Job C2: `make run SIM=mujoco ROBOT=ffw_sg2` in the container: sim/scripts/run_scene.sh starts the ONE motion service on the SG2
in MuJoCo (python -m aiworker_robot.real --link mujoco) instead of the BG2's scene_server.py, in the sim's own ROS domain, and the
RUNNING line carries the ROS words. Run here without docker and without ROS, with fake pythons that record how they were called
(the same harness idea as tests/test_run_scripts.py). Job AB: the BG2 start is the same scene server, now in the sim's isolated ROS
domain too, with the same ROS words in the RUNNING line.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))  # the helper next to the tests
from body_needed import body_folder, needs_body  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / 'sim' / 'scripts' / 'run_scene.sh'
SERVER = '''import http.server, json, os, sys
port = int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else int(os.environ["PORT"])
with open(os.environ["RECORD"] + "." + os.path.basename(os.environ["WHO"]), "w") as record:
    json.dump({"argv": sys.argv, "env": dict(os.environ)}, record)
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = b'{"ok": true}'
        self.send_response(200); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def log_message(self, *a): pass
http.server.ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
'''
DOMAIN_ANSWER = '41'  # what `python -m aiworker_robot.real.sim_ros_backend domain` prints for the profile (tested separately)


def free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def script(*args, env):
    inherited = {k: v for k, v in os.environ.items() if k not in ('ROBOT_BODY_DIR', 'ROS', 'ROS_DOMAIN_ID')}
    body = body_folder()
    extra = {'SIM_PROC_SH': str(body / 'mk' / 'sh' / 'sim_proc.sh')} if body else {}
    return subprocess.run(['bash', str(SCRIPT), *args], capture_output=True, text=True, env=dict(inherited, **extra, **env), timeout=120)


@unittest.skipUnless(body_folder(), 'needs robot_body (mk/sh/sim_proc.sh)')
class RunSceneForTheSg2(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.sim = Path(self.tmp.name)
        for scene in ('x', 'sg2/x'):
            (self.sim / 'scenes' / scene).parent.mkdir(parents=True, exist_ok=True)
            (self.sim / 'scenes' / (scene + '.xml')).write_text('<mujoco/>')
        model = self.sim / 'third_party' / 'robotis_mujoco_menagerie' / 'robotis_ffw'
        model.mkdir(parents=True)
        for robot in ('ffw_bg2', 'ffw_sg2'):
            (model / (robot + '.xml')).write_text('<mujoco/>')
        (self.sim / 'scripts').mkdir()
        self.server = self.sim / 'fake_server.py'
        self.server.write_text(SERVER)
        self.record = str(self.sim / 'record')
        self.make_python('mujoco_venv/bin/python', 'scene')  # the scene server's / the service's python
        self.make_python('aiworker_venv/bin/python', 'api')  # the API's python
        (self.sim / 'scripts' / 'scene_server.py').write_text('# the BG2 scene server: the fake python ignores the script\n')
        self.scene_port, self.api_port = free_port(), free_port()
        self.env = {'SIM_ROOT': str(self.sim), 'VENV_ROOT': str(self.sim / 'venv'), 'SCENE': 'x', 'PORT': str(self.api_port),
                    'SCENE_PORT': str(self.scene_port), 'API_HOST': '127.0.0.1', 'ROS_DISTRO': 'humble', 'RECORD': self.record,
                    'ROS_DOMAIN_ID': '52', 'ZENOH_CONFIG_OVERRIDE': 'connect/endpoints=["tcp/192.168.6.2:7447"]',
                    'RMW_IMPLEMENTATION': 'rmw_zenoh_cpp'}
        self.addCleanup(script, 'stop', env=self.env)

    def make_python(self, relative, who):
        """A fake python: it answers `-m ...sim_ros_backend domain`, else records argv and env and serves /health on --port."""
        path = self.sim / 'venv' / relative
        path.parent.mkdir(parents=True)
        path.write_text('#!/bin/sh\ncase "$*" in *sim_ros_backend*) echo %s; exit 0;; esac\nWHO=%s exec %s %s "$@"\n'
                        % (DOMAIN_ANSWER, who, sys.executable, self.server))
        path.chmod(0o755)

    def start(self, **env):
        done = script('start', env=dict(self.env, **env))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return {who: json.loads(Path(self.record + '.' + who).read_text()) for who in ('scene', 'api')}

    def test_the_sg2_runs_the_one_service_on_the_mujoco_link_not_the_bg2_scene_server(self):
        calls = self.start(ROBOT='ffw_sg2')
        argv = ' '.join(calls['scene']['argv'])
        self.assertIn('-m aiworker_robot.real --link mujoco --profile ffw_sg2', argv)
        self.assertIn('--host 127.0.0.1 --port %d' % self.scene_port, argv)  # loopback only
        self.assertIn('--scene sg2/x', argv)  # a scene of the SG2's own folder
        self.assertIn('--latch-dir %s' % (self.sim / 'out' / 'sg2_sim_latch'), argv)  # not the real service's latch
        self.assertIn('--ros-status-file %s' % (self.sim / 'out' / ('ros_status_%d.txt' % self.scene_port)), argv)
        self.assertNotIn('scene_server.py', argv)

    def test_both_servers_get_the_sims_own_isolated_ros_environment(self):
        calls = self.start(ROBOT='ffw_sg2')
        for who in ('scene', 'api'):
            env = calls[who]['env']
            self.assertEqual(env['ROS_DOMAIN_ID'], DOMAIN_ANSWER, who)
            self.assertEqual(env['ROS_LOCALHOST_ONLY'], '1', who)
            self.assertEqual(env['ROS_AUTOMATIC_DISCOVERY_RANGE'], 'LOCALHOST', who)
            self.assertEqual([key for key in env if key.startswith(('ZENOH_', 'RMW_ZENOH'))], [], who)
            self.assertNotIn('zenoh', env.get('RMW_IMPLEMENTATION', '').lower(), who)

    def test_the_api_runs_as_the_sg2_so_its_site_is_sg2_sim(self):
        calls = self.start(ROBOT='ffw_sg2')
        self.assertEqual(calls['api']['env']['ROBOT'], 'ffw_sg2')

    def test_ros_0_reaches_the_service(self):
        calls = self.start(ROBOT='ffw_sg2', ROS='0')
        self.assertEqual(calls['scene']['env']['ROS'], '0')

    def test_an_unknown_domain_is_said_and_the_service_still_starts(self):
        path = self.sim / 'venv' / 'mujoco_venv' / 'bin' / 'python'
        path.write_text(path.read_text().replace('echo %s; exit 0' % DOMAIN_ANSWER, 'exit 1'))  # robot_body without simros
        done = script('start', env=dict(self.env, ROBOT='ffw_sg2'))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn('ROS domain is unknown', done.stderr)

    def test_the_bg2_start_runs_the_scene_server_in_the_sims_own_isolated_ros_domain(self):
        calls = self.start(ROBOT='ffw_bg2')  # job AB: the BG2 sim publishes ROS like the robot, so it is isolated like the SG2 sim
        argv = ' '.join(calls['scene']['argv'])
        self.assertIn('scene_server.py', argv)  # still the BG2's scene server, not the SG2's service
        self.assertNotIn('aiworker_robot.real', argv)
        self.assertEqual(calls['scene']['env']['SCENE'], 'x')
        for who in ('scene', 'api'):
            env = calls[who]['env']
            self.assertEqual(env['ROS_DOMAIN_ID'], DOMAIN_ANSWER, who)  # the sim's 40 + slot, not the release's 52
            self.assertEqual(env['ROS_LOCALHOST_ONLY'], '1', who)
            self.assertEqual([key for key in env if key.startswith(('ZENOH_', 'RMW_ZENOH'))], [], who)
            self.assertNotIn('zenoh', env.get('RMW_IMPLEMENTATION', '').lower(), who)
        status_file = self.sim / 'out' / ('ros_status_%d.txt' % self.scene_port)
        self.assertEqual(calls['scene']['env']['ROS_STATUS_FILE'], str(status_file))  # make reads the ROS words there

    def test_the_bg2_domain_is_asked_for_its_own_profile(self):
        path = self.sim / 'venv' / 'mujoco_venv' / 'bin' / 'python'
        asked = self.sim / 'asked'
        path.write_text(path.read_text().replace('echo %s; exit 0' % DOMAIN_ANSWER, 'echo "$*" > %s; echo %s; exit 0' % (asked, DOMAIN_ANSWER)))
        self.start(ROBOT='ffw_bg2')
        self.assertTrue(asked.read_text().strip().endswith('sim_ros_backend domain ffw_bg2'), asked.read_text())

    def test_ros_0_reaches_the_bg2_scene_server_and_the_api_polls_http_cameras(self):
        calls = self.start(ROBOT='ffw_bg2', ROS='0')
        self.assertEqual(calls['scene']['env']['ROS'], '0')
        self.assertIn('--camera-kind http', ' '.join(calls['api']['argv']))  # no ROS topics: the dashboard polls the scene server

    def test_ros_on_leaves_the_api_cameras_to_auto(self):
        for robot in ('ffw_bg2', 'ffw_sg2'):
            calls = self.start(ROBOT=robot)
            self.assertIn('--camera-kind auto', ' '.join(calls['api']['argv']), robot)
            script('stop', env=self.env)

    def test_the_isaac_start_stays_outside_ros(self):
        self.make_python('issac_venv/bin/python', 'scene')  # the Isaac scene server's python
        self.addCleanup(script, 'stop', env=dict(self.env, BACKEND='issac'))
        done = script('start', env=dict(self.env, ROBOT='ffw_bg2', BACKEND='issac'))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        calls = {who: json.loads(Path(self.record + '.' + who).read_text()) for who in ('scene', 'api')}
        self.assertNotEqual(calls['scene']['env'].get('ROS_DOMAIN_ID'), DOMAIN_ANSWER)  # not isolated: Isaac has no ROS side here
        self.assertNotIn('ROS_STATUS_FILE', calls['scene']['env'])
        self.assertIn('--camera-kind http', ' '.join(calls['api']['argv']))  # as before: Isaac frames are polled

    def test_a_scene_that_does_not_exist_for_the_sg2_is_refused(self):
        done = script('start', env=dict(self.env, ROBOT='ffw_sg2', SCENE='nope'))
        self.assertNotEqual(done.returncode, 0)
        self.assertIn('no scene sg2/nope', done.stderr)
        time.sleep(0.1)


@needs_body
class RunningLineCarriesTheRosWords(unittest.TestCase):
    """`make run SIM=mujoco ROBOT=ffw_sg2` (dry): the spec of the RUNNING line asks for the ROS words; ROS=0 reaches the container."""

    def dry_run(self, *words):
        """(the recipe lines, the spec the inner make gives the verdict tool) of a dry `make run SIM=mujoco`."""
        with tempfile.TemporaryDirectory() as folder:
            spec_file = Path(folder) / 'spec'
            env = {k: v for k, v in os.environ.items() if k not in ('MAKEFLAGS', 'MFLAGS', 'MAKELEVEL', 'MAKEOVERRIDES', 'ROS')}
            done = subprocess.run(['make', '-n', 'run', 'SIM=mujoco', 'PY=python3', 'RUN_VERDICT=0', 'ROBOT_RUN_SPEC=%s' % spec_file,
                                   *words], cwd=REPO, env=env, capture_output=True, text=True, timeout=60)
            return done.stdout, spec_file.read_text() if spec_file.exists() else ''

    def test_the_sg2_spec_reads_the_status_file_from_the_container(self):
        _, spec = self.dry_run('ROBOT=ffw_sg2')
        found = [line for line in spec.splitlines() if line.startswith('ros_cmd=')]
        self.assertEqual(len(found), 1, spec)
        self.assertRegex(found[0], r'^ros_cmd=docker exec aiworker_\w+ cat /workdir/aiworker_robot/sim/out/ros_status_\d+\.txt$')

    def test_the_bg2_spec_reads_the_status_file_from_the_container_too(self):
        _, spec = self.dry_run('ROBOT=ffw_bg2')  # job AB: the BG2 sim says its ROS words in the RUNNING line like the SG2 sim
        found = [line for line in spec.splitlines() if line.startswith('ros_cmd=')]
        self.assertEqual(len(found), 1, spec)
        self.assertRegex(found[0], r'^ros_cmd=docker exec aiworker_\w+ cat /workdir/aiworker_robot/sim/out/ros_status_\d+\.txt$')

    def test_ros_0_is_handed_to_the_scene_script_only_when_given(self):
        given, _ = self.dry_run('ROBOT=ffw_sg2', 'ROS=0')
        self.assertRegex(given, r' -e ROS=0 .*run_scene\.sh start')
        absent, _ = self.dry_run('ROBOT=ffw_sg2')
        self.assertNotRegex(absent, r' -e ROS=')


if __name__ == '__main__':
    unittest.main()
