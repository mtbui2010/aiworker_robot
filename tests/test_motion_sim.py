"""MOTION=1 of the scene server in real MuJoCo: gravity compensation, the HTTP motion routes, loopback only.

Needs mujoco, the robot model and robot_body (python of env kcare_mujoco or sim); skips elsewhere.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import json
import math
import os
import socket
import subprocess
import sys
import time
import unittest
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helper next to the tests, also under -m unittest
from body_needed import body_folder  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'sim' / 'scripts'
sys.path.insert(0, str(SCRIPTS))
os.environ.setdefault('MUJOCO_GL', 'egl')

try:
    import mujoco
    import scene_loader
    READY = scene_loader.models_available() and body_folder() is not None
except ImportError:  # system python has no mujoco: the tests skip
    READY = False


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def server_env(port, **extra):
    env = {k: v for k, v in os.environ.items() if k not in ('API_HOST', 'MOTION')}
    env.update(SCENE='workbench_pick_place', PORT=str(port), AIWORKER_ROS_CAMERAS='off',
               PYTHONPATH=os.pathsep.join(filter(None, [str(body_folder()), env.get('PYTHONPATH')])))
    env.update(extra)
    return env


def call(url, body=None):
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url, data=data, headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.loads(response.read())


def listening_hosts(port):
    """The IPv4 addresses (hex, /proc/net/tcp) that listen on `port`."""
    rows = [line.split() for line in Path('/proc/net/tcp').read_text().splitlines()[1:]]
    return {row[1].split(':')[0] for row in rows if row[1].endswith(':%04X' % port) and row[3] == '0A'}


def start_server(port, **extra):
    """scene_server.py on `port`, up when /health answers."""
    proc = subprocess.Popen([sys.executable, '-B', str(SCRIPTS / 'scene_server.py')], env=server_env(port, **extra),
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    for _ in range(60):
        try:
            call('http://127.0.0.1:%d/health' % port)
            return proc
        except OSError:
            time.sleep(1)
    proc.kill()
    raise RuntimeError('scene server did not start: %s' % proc.communicate()[0][-2000:])


def ready_arm_sag(compensated):
    """The largest arm joint error (rad) after 2 s of holding the ready pose from the top of the lift."""
    pose = dict(scene_loader.READY_POSE, lift_joint=0.0)
    kwargs = {'gravity_compensation': True} if compensated else {}
    model, data = scene_loader.load_scene('workbench_pick_place', pose, **kwargs)
    scene_loader.step(model, data, 1000)
    return max(abs(float(data.qpos[model.joint(name).qposadr[0]]) - pose.get(name, 0.0))
               for name in ('arm_l_joint%d' % i for i in range(1, 8)))


@unittest.skipUnless(READY, 'needs mujoco, robot_body and sim/scripts/fetch_models.sh to have run')
class GravityTest(unittest.TestCase):
    def test_the_arms_sag_without_compensation_and_hold_with_it(self):
        self.assertGreater(ready_arm_sag(False), 0.005)  # the default scene keeps its old physics
        self.assertLess(ready_arm_sag(True), 0.001)


@unittest.skipUnless(READY, 'needs mujoco, robot_body and sim/scripts/fetch_models.sh to have run')
class MotionServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        port = free_port()
        cls.proc = start_server(port, MOTION='1')
        cls.base = 'http://127.0.0.1:%d' % port

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        cls.proc.communicate(timeout=20)

    def move(self, targets):
        return call(self.base + '/move_joints', {'targets': targets})

    def test_the_server_binds_loopback_when_motion_is_on(self):
        self.assertEqual(listening_hosts(int(self.base.rsplit(':', 1)[1])), {'0100007F'})

    def test_the_lift_and_a_straight_line_arrive(self):
        out = self.move({'lift_joint': 0.0})
        self.assertTrue(out['success'], out)
        self.assertAlmostEqual(out['final']['lift_joint'], 0.0, delta=0.004)
        before = call(self.base + '/tool_pose?arm=left')
        target = [before['position'][0], before['position'][1], before['position'][2] + 0.03]
        out = call(self.base + '/move_cartesian',
                   {'arm': 'left', 'position': target, 'quaternion': before['quaternion']})
        self.assertTrue(out['success'], out)
        after = call(self.base + '/tool_pose?arm=left')['position']
        self.assertLess(math.dist(after, target), 0.005)

    def test_an_unreachable_pose_answers_success_false(self):
        out = call(self.base + '/move_cartesian',
                   {'arm': 'left', 'position': [3.0, 0.0, 1.0], 'quaternion': [1.0, 0.0, 0.0, 0.0]})
        self.assertEqual((out['success'], out['status']), (False, 'unreachable'), out)

    def test_an_unknown_joint_is_a_400(self):
        with self.assertRaises(urllib.error.HTTPError) as raised:
            self.move({'nose_joint': 0.1})
        self.assertEqual(raised.exception.code, 400)

    def test_all_19_joints_are_reported(self):
        self.assertEqual(len(call(self.base + '/joint_states')['joints']), 19)


@unittest.skipUnless(READY, 'needs mujoco, robot_body and sim/scripts/fetch_models.sh to have run')
class MotionOffBindTest(unittest.TestCase):
    def test_the_server_binds_loopback_when_motion_is_off_and_no_host_is_given(self):
        port = free_port()
        proc = start_server(port)
        try:
            self.assertEqual(listening_hosts(port), {'0100007F'})
        finally:
            proc.terminate()  # only the server this test started
            proc.communicate(timeout=20)


@unittest.skipUnless(READY, 'needs mujoco, robot_body and sim/scripts/fetch_models.sh to have run')
class RefusalTest(unittest.TestCase):
    def test_motion_on_a_network_address_refuses_to_start(self):
        done = subprocess.run([sys.executable, '-B', str(SCRIPTS / 'scene_server.py')],
                              env=server_env(free_port(), MOTION='1', API_HOST='0.0.0.0'),
                              capture_output=True, text=True, timeout=60)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn('non-loopback', done.stderr)


if __name__ == '__main__':
    unittest.main()
