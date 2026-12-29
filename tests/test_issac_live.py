"""`make run SIM=issac` is a live service: the declaration, the driver, the scene server on the main loop, the scripts
and the make targets. No Isaac Sim, no GPU, no docker: a fake world stands in for PhysX and the renderer.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import contextlib
import io
import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helpers next to the tests, also under -m unittest
from body_needed import body_folder, needs_body  # noqa: E402
from test_run_scripts import FAKE_SERVER, free_port, port_open, run  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'sim' / 'scripts'))
os.environ.setdefault('MUJOCO_GL', 'egl')

try:
    import mujoco  # noqa: F401
    import scene_loader
    READY = scene_loader.models_available() and body_folder() is not None
except ImportError:  # system python has no mujoco: those tests skip
    READY = False


class FakeWorld:
    """Joints follow their position targets at 2 units/s; free bodies stay where they are put."""

    def __init__(self, driver):
        self.driver, self.dt = driver, driver.model.opt.timestep
        driver._addresses = driver._joint_addresses()
        joints, roots = driver._values(*driver._addresses)
        self.joints = {name: list(state) for name, state in joints.items()}
        self.roots, self.positions, self.closed = dict(roots), {}, False

    def set_targets(self, positions, velocities):
        self.positions = dict(positions)

    def step(self):
        for name, state in self.joints.items():
            want = self.positions.get(name, state[0])
            move = max(-2.0 * self.dt, min(2.0 * self.dt, want - state[0]))
            state[0], state[1] = state[0] + move, move / self.dt

    def read(self):
        return {name: tuple(state) for name, state in self.joints.items()}, dict(self.roots)

    def write(self, joints, roots):
        self.joints.update({name: list(state) for name, state in joints.items()})
        self.roots.update(roots)

    def render(self, names):
        return {name: (640, 480, bytes(640 * 480 * 3)) for name in names}

    def stage_manifest(self):
        from robot_body.unified.isaac.content import content_manifest
        return content_manifest(self.driver.model, self.driver.declared['camera']['cameras'])

    def alive(self):
        return True

    def close(self, exit_code=0):
        self.closed = True
        FakeWorld.closed_with.append(exit_code)
        print('PROCESS ENDS %d' % exit_code, flush=True)  # real Isaac ends here: later lines are lost


FakeWorld.closed_with = []


def declaration():
    from robot_body.unified.declaration import load_declaration
    return load_declaration(ROOT / 'robot.yaml', 'ffw_bg2', backend='issac')  # D1: the BG2 is named, the default is the SG2 now


@needs_body
class Declared(unittest.TestCase):
    def test_the_issac_backend_names_the_aiworker_driver_and_the_mujoco_scene(self):
        found = declaration()
        self.assertEqual(found.backend.driver, 'aiworker_robot.isaac_driver:build')
        from robot_body.unified.declaration import load_declaration
        # D1: the BG2 is named, the default is the SG2 now
        self.assertEqual(found.backend.scene, load_declaration(ROOT / 'robot.yaml', 'ffw_bg2', backend='mujoco').backend.scene)


@unittest.skipUnless(READY, 'needs mujoco, robot_body and sim/scripts/fetch_models.sh to have run')
class Driver(unittest.TestCase):
    def test_it_is_the_aiworker_driver_on_the_isaac_engine_and_writes_its_parity(self):
        from aiworker_robot import isaac_driver
        from aiworker_robot.mujoco_driver import AiworkerMujocoDriver
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, ISSAC_OUT=folder):
            driver = isaac_driver.build(declaration(), world_factory=FakeWorld)
            self.addCleanup(driver.close)
            self.assertIsInstance(driver, AiworkerMujocoDriver)
            self.assertEqual(driver.device, 'isaac')
            report = json.loads((Path(folder) / 'parity.json').read_text())
            self.assertGreater(report['compared'], 0)
            self.assertEqual(report['differences'], [])

    def test_the_scene_server_serves_the_isaac_backend_while_the_main_thread_steps(self):
        from aiworker_robot import isaac_driver
        real_start = isaac_driver.start_isaac
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(
                os.environ, BACKEND='issac', MOTION='1', ISSAC_OUT=folder, SCENE_MANIFEST_DIR=folder), \
                mock.patch.object(isaac_driver, 'start_isaac', lambda driver, factory=None: real_start(driver, FakeWorld)):
            sys.modules.pop('scene_server', None)  # its settings are read at import
            import scene_server
            self.addCleanup(sys.modules.pop, 'scene_server', None)
            door = scene_server.build_door(port=0)
            stop, seen = threading.Event(), {}

            def client():
                url = 'http://127.0.0.1:%d' % door.port
                try:
                    seen['health'] = json.loads(urllib.request.urlopen(url + '/health', timeout=30).read())
                    body = {'capability': 'joints', 'command': 'move', 'params': {'targets': {'head_joint2': 0.2}}}
                    request = urllib.request.Request(url + '/command', data=json.dumps(body).encode(),
                                                     headers={'Content-Type': 'application/json'})
                    seen['move'] = json.loads(urllib.request.urlopen(request, timeout=60).read())
                    seen['camera'] = urllib.request.urlopen(url + '/camera/head_cam.png', timeout=30).read()[:4]
                finally:
                    stop.set()

            thread = threading.Thread(target=client, daemon=True)
            thread.start()
            try:
                scene_server.serve(door, stop)  # returns when the client sets the event
            finally:
                door.close()
                door.api.close()
            thread.join(5)
            self.assertTrue(seen['health']['ok'], seen)
            self.assertEqual((seen['move']['status'], seen['move']['device']), ('succeeded', 'isaac'), seen['move'])
            self.assertEqual(seen['camera'], b'\x89PNG')


@unittest.skipUnless(READY, 'needs mujoco, robot_body and sim/scripts/fetch_models.sh to have run')
class ExitStatus(unittest.TestCase):
    """Closing Isaac ENDS the process with the status the world gets: a failure must hand it a 1, after its line."""

    def setUp(self):
        from aiworker_robot import isaac_driver
        real_start = isaac_driver.start_isaac
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for patch in (mock.patch.dict(os.environ, BACKEND='issac', MOTION='1', ROBOT='ffw_bg2', ISSAC_OUT=folder.name,
                                      SCENE_MANIFEST_DIR=folder.name),
                      mock.patch.object(isaac_driver, 'start_isaac', lambda driver, factory=None: real_start(driver, FakeWorld)),
                      mock.patch.dict(sys.modules, camera_publisher=mock.Mock()),
                      mock.patch.object(signal, 'signal'), mock.patch.object(sys, 'path', list(sys.path))):
            patch.start()
            self.addCleanup(patch.stop)
        FakeWorld.closed_with = []
        sys.modules.pop('scene_server', None)  # its settings are read at import
        self.addCleanup(sys.modules.pop, 'scene_server', None)
        self.said = io.StringIO()

    def scene_server(self):
        import scene_server
        scene_server.PORT = 0
        return scene_server

    def said_before_the_end(self, words):
        text = self.said.getvalue()
        self.assertIn(words, text)
        self.assertLess(text.index(words), text.index('PROCESS ENDS'), text)

    def test_a_service_that_cannot_listen_ends_with_one(self):
        from aiworker_robot import service
        server = self.scene_server()
        with mock.patch.object(service, 'AiworkerService', side_effect=OSError('address already in use')), \
                contextlib.redirect_stdout(self.said), self.assertRaises(OSError):
            server.build_door(port=0)
        self.assertEqual(FakeWorld.closed_with, [1])
        self.said_before_the_end('FAILED scene server: address already in use')

    def run_main(self, serve):
        server = self.scene_server()
        build = server.build_door
        with mock.patch.object(server, 'serve', serve), mock.patch.object(server, 'build_door', lambda: build(port=0)), \
                contextlib.redirect_stdout(self.said):
            server.main()

    def test_a_scene_server_whose_loop_dies_ends_with_one(self):
        with self.assertRaises(RuntimeError):
            self.run_main(mock.Mock(side_effect=RuntimeError('the renderer is gone')))
        self.assertEqual(FakeWorld.closed_with, [1])
        self.said_before_the_end('FAILED scene server: the renderer is gone')

    def test_a_scene_server_stopped_normally_ends_with_zero(self):
        self.run_main(lambda door, stop: None)
        self.assertEqual(FakeWorld.closed_with, [0])

    def suite_run(self, outcome):
        """live_suite.main with run_live_suite replaced by `outcome`."""
        sys.path.insert(0, str(ROOT / 'sim' / 'isaac'))
        import live_suite
        from robot_body.unified.isaac import check
        with mock.patch.object(check, 'run_live_suite', outcome), contextlib.redirect_stdout(self.said):
            return live_suite.main(['--port', '0'])

    def test_the_live_suite_ends_with_the_status_of_its_scenarios(self):
        for failed, code in ((0, 0), (2, 1)):
            FakeWorld.closed_with = []
            self.assertEqual(self.suite_run(mock.Mock(return_value={'failed': failed})), code)
            self.assertEqual(FakeWorld.closed_with, [code])

    def test_a_live_suite_that_breaks_says_why_and_ends_with_one(self):
        self.assertEqual(self.suite_run(mock.Mock(side_effect=RuntimeError('no luck'))), 1)
        self.assertEqual(FakeWorld.closed_with, [1])
        self.said_before_the_end('FAILED live suite: no luck')


class RunSceneIssac(unittest.TestCase):
    """run_scene.sh with BACKEND=issac, against fake venvs and fake servers."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.sim, self.out = root / 'sim', root / 'run_out'
        model = self.sim / 'third_party' / 'robotis_mujoco_menagerie' / 'robotis_ffw'
        for folder in (model, self.sim / 'scenes', self.sim / 'scripts'):
            folder.mkdir(parents=True)
        (model / 'ffw_bg2.xml').write_text('<mujoco/>')
        (self.sim / 'scenes' / 'x.xml').write_text('<mujoco/>')
        self.note, self.api_note = root / 'scene.json', root / 'api.json'
        dump = ('import json, os, pathlib, sys\npathlib.Path(%r).write_text(json.dumps({"env": dict(os.environ), '
                '"argv": sys.argv, "exe": sys.executable}))\n')
        (self.sim / 'scripts' / 'scene_server.py').write_text(dump % str(self.note) + FAKE_SERVER)
        fake_api = root / 'fake_api.py'
        fake_api.write_text(dump % str(self.api_note) + FAKE_SERVER)
        for venv, script in (('issac_venv', '"$@"'), ('aiworker_venv', '%s "$@"' % fake_api)):
            python = root / 'venv' / venv / 'bin' / 'python'
            python.parent.mkdir(parents=True)
            python.write_text('#!/bin/sh\nexec %s %s\n' % (sys.executable, script))
            python.chmod(0o755)
        setup = root / 'ros_setup.bash'  # a ROS release that puts its own paths on the environment
        setup.write_text('export PYTHONPATH=/opt/ros/fake/python\nexport LD_LIBRARY_PATH=/opt/ros/fake/lib\n')
        self.scene_port, self.api_port = free_port(), free_port()
        self.env = {'SIM_ROOT': str(self.sim), 'VENV_ROOT': str(root / 'venv'), 'RUN_OUT': str(self.out), 'SCENE': 'x',
                    'ROBOT': 'ffw_bg2',  # D1: the Isaac driver is the BG2's; the script's default is the SG2 now
                    'PORT': str(self.api_port), 'SCENE_PORT': str(self.scene_port), 'BACKEND': 'issac', 'MOTION': '1',
                    'ROS_SETUP': str(setup), 'AIWORKER_REPO': '/code/aiworker', 'ROBOT_BODY_DIR': '/code/body',
                    'ROBOT_AGENT_DIR': '/code/agent', 'API_HOST': '127.0.0.1'}
        self.addCleanup(run, 'run_scene.sh', 'stop', env=self.env)

    def start(self):
        result = run('run_scene.sh', 'start', env=self.env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_both_servers_start_with_the_isaac_python_and_without_the_ros_paths(self):
        self.start()
        scene = json.loads(self.note.read_text())['env']
        self.assertEqual(scene['BACKEND'], 'issac')
        self.assertEqual(scene['PYTHONPATH'], '/code/aiworker:/code/body')
        self.assertNotIn('LD_LIBRARY_PATH', scene)
        self.assertEqual(scene['ISSAC_OUT'], str(self.out / ('issac_%d' % self.scene_port)))
        self.assertTrue(scene['SCENE_MANIFEST_DIR'].startswith(str(self.out)))

    def test_the_api_reads_the_same_code_and_polls_the_cameras_over_http(self):
        self.start()
        api = json.loads(self.api_note.read_text())
        self.assertIn('--camera-kind', api['argv'])
        self.assertEqual(api['argv'][api['argv'].index('--camera-kind') + 1], 'http')
        self.assertEqual(api['env']['PYTHONPATH'].split(':')[:3], ['/code/aiworker', '/code/body', '/code/agent'])

    def test_stop_ends_every_isaac_server_whatever_ports_are_named_and_leaves_mujoco_alone(self):
        self.start()
        mujoco_pid = self.out / 'scene_9999.pid'
        mujoco_pid.write_text('999999999')
        self.assertTrue((self.out / ('issac_scene_%d.pid' % self.scene_port)).exists())
        run('run_scene.sh', 'stop', env=dict(self.env, PORT=str(free_port()), SCENE_PORT=str(free_port())))
        time.sleep(0.5)
        self.assertFalse(port_open(self.scene_port) or port_open(self.api_port))
        self.assertEqual([p.name for p in self.out.glob('*.pid')], ['scene_9999.pid'])

    def test_without_the_isaac_venv_nothing_starts_and_the_install_is_named(self):
        env = dict(self.env, VENV_ROOT=str(self.out / 'nowhere'))
        result = run('run_scene.sh', 'start', env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('make install SIM=issac', result.stderr)
        self.assertFalse(port_open(self.scene_port) or port_open(self.api_port))


def make(*args, **env):
    """A dry run from a top-level make with DOCKER=echo."""
    base = {k: v for k, v in os.environ.items() if k not in ('MAKELEVEL', 'MAKEFLAGS', 'MFLAGS', 'ISSAC_SPEC', 'AUTO_INSTALL')}
    return subprocess.run(['make', '--no-print-directory', '-n', 'DOCKER=echo', *args], cwd=ROOT, capture_output=True,
                          text=True, env={**base, **env})


def run_out(checkout):
    """Where in the container every checkout keeps pid files, logs and outputs (mk/issac.mk ISSAC_RUN_OUT)."""
    done = subprocess.run(['git', '-C', str(checkout), 'rev-parse', '--path-format=absolute', '--git-common-dir'],
                          capture_output=True, text=True)
    return '/workdir/%s/sim/out/issac' % Path(done.stdout.strip()).parent.name


@needs_body
class MakeRun(unittest.TestCase):
    def test_run_starts_the_live_service_from_this_checkout_after_the_gpu_check(self):
        out = make('run', 'SIM=issac', 'ROS_DISTRO=jazzy').stdout
        self.assertNotIn('not built yet', out)
        start = out.index('run_scene.sh start')
        self.assertLess(out.index('gpu_free.sh'), start)
        self.assertIn('/workdir/%s/sim/scripts/run_scene.sh' % ROOT.name, out)
        for text in ('BACKEND=issac', 'PORT=21022', 'SCENE_PORT=22021', 'MOTION=1', 'SCENE=workbench_pick_place',
                     'RUN_OUT=%s ' % run_out(ROOT), 'OMNI_KIT_ACCEPT_EULA'):
            self.assertIn(text, out)

    def test_every_pid_log_and_output_path_is_in_the_one_run_folder(self):
        """The one writable place, so status and terminate of any checkout see the same sim."""
        for args in (('run', 'SIM=issac'), ('check', 'SIM=issac'), ('terminate-issac',), ('status', 'SIM=issac'),
                     ('logs', 'SIM=issac')):
            out = make(*args, 'ROS_DISTRO=jazzy', 'AUTO_INSTALL=0').stdout
            self.assertNotIn('/tmp/aiworker_issac', out, args)
            self.assertIn(run_out(ROOT), out, args)
        view = run_out(ROOT) + '/view'
        out = make('check', 'SIM=issac', 'ROS_DISTRO=jazzy', 'AUTO_INSTALL=0').stdout
        for text in ('--out %s/view.json' % view, 'echo $! > %s/view.pid' % view, 'PYTHONDONTWRITEBYTECODE=1'):
            self.assertIn(text, out)

    def test_run_never_names_the_owners_sim_mount_as_a_place_to_run_or_write(self):
        out = make('run', 'SIM=issac', 'ROS_DISTRO=jazzy', 'AUTO_INSTALL=0').stdout
        live = [line for line in out.splitlines() if 'run_scene.sh' in line]
        self.assertTrue(live)
        for line in live:
            self.assertNotIn(' /sim/', line)
        self.assertNotIn('ensure-issac', out)

    def test_run_refuses_a_skeleton_variant_before_any_docker_command(self):
        out = make('run', 'SIM=issac', 'ROBOT=ffw_sg2', 'ROS_DISTRO=jazzy').stdout
        self.assertLess(out.index('--backend issac'), out.index('exec'))

    def test_status_logs_and_terminate_speak_of_the_live_service(self):
        for goal, word in (('status', 'status'), ('logs', 'logs'), ('terminate-issac', 'stop')):
            args = (goal,) if goal == 'terminate-issac' else (goal, 'SIM=issac')
            out = make(*args, 'ROS_DISTRO=jazzy').stdout
            self.assertIn('run_scene.sh %s' % word, out, goal)


@needs_body
class GpuFree(unittest.TestCase):
    """robot_body's mk/isaac/gpu_free.sh: Isaac starts only when no other compute process (than speaches, ollama) holds the GPU."""

    def check(self, listed, **env):
        with tempfile.TemporaryDirectory() as folder:
            tool = Path(folder) / 'nvidia-smi'
            tool.write_text('#!/bin/sh\nprintf "%s"\n' % listed)
            tool.chmod(0o755)
            return subprocess.run(['bash', str(body_folder() / 'mk' / 'isaac' / 'gpu_free.sh')], capture_output=True, text=True,
                                  env={**os.environ, 'NVIDIA_SMI': str(tool), **env})

    def test_speaches_and_ollama_are_allowed(self):
        self.assertEqual(self.check(r'1, /x/speaches/bin/python\n2, /usr/bin/ollama\n').returncode, 0)

    def test_another_compute_process_refuses_and_is_named(self):
        result = self.check(r'7, /venv/issac_venv/bin/python\n')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('issac_venv', result.stderr)

    def test_no_nvidia_smi_refuses(self):
        result = self.check('', NVIDIA_SMI='/nonexistent/nvidia-smi')
        self.assertNotEqual(result.returncode, 0)


class EvidenceFiles(unittest.TestCase):
    """sim/isaac/evidence.py turns what a live run wrote into the evidence files; it types no number of its own."""

    def setUp(self):
        sys.path.insert(0, str(ROOT / 'sim' / 'isaac'))
        import evidence
        self.evidence = evidence

    def test_each_kind_keeps_the_required_keys_from_the_live_file(self):
        live = {'passed': 9, 'failed': 0, 'skipped': 1, 'results': {'test_a': 'passed'}}
        self.assertEqual(self.evidence.shaped('behaviour', live),
                         {'passed': 9, 'failed': 0, 'skipped': 1, 'scenarios': {'test_a': 'passed'}})
        perf = {'camera_fps': {'head_cam': 2.9}, 'realtime_factor': 0.99, 'window_s': 10.0}
        self.assertEqual(self.evidence.shaped('perf', perf), perf)
        parity = {'compared': 3, 'differences': []}
        self.assertEqual(self.evidence.shaped('parity', parity), parity)

    def test_a_live_file_without_the_numbers_is_refused(self):
        with self.assertRaises(KeyError):
            self.evidence.shaped('perf', {'camera_fps': {}})


if __name__ == '__main__':
    unittest.main()
