"""A fake of the scene server's motion routes (robot_body HttpDoor with a motion provider), for the skill tests.

It keeps joint positions and tool poses in memory: a move "arrives" at once. Switches let a test make a move
fail or stop a joint short (a gripper on an object). It is as strict as the door about what it accepts.
"""
import json
import math
import os
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

ARM_SIDES = {'left': 'l', 'right': 'r'}
JOINTS = (['lift_joint', 'head_joint1', 'head_joint2']
          + ['arm_%s_joint%d' % (side, i) for side in 'lr' for i in range(1, 8)]
          + ['gripper_l_joint1', 'gripper_r_joint1'])


class FakeRobot:
    """The state behind the fake door."""

    def __init__(self):
        self.joints = {name: 0.0 for name in JOINTS}
        self.poses = {arm: {'position': [0.3, 0.2 if arm == 'left' else -0.2, 0.9],
                            'quaternion': [0.0, 0.0, 0.0, 1.0]} for arm in ARM_SIDES}
        self.requests = []  # (method, path, body or None) in arrival order
        self.blocked = {}  # {joint: position it cannot pass}: the move stops there and fails
        self.blocked_status = 'aborted'  # the status of a move that met an obstacle
        self.fail_with = None  # (status, message): every move fails without moving

    def posts(self, path):
        """The bodies of every POST to `path`."""
        return [body for method, where, body in self.requests if (method, where) == ('POST', path)]

    def move_joints(self, targets):
        unknown = sorted(set(targets) - set(self.joints))
        if unknown:
            raise ValueError('unknown joint(s): %s' % ', '.join(unknown))
        if self.fail_with:
            return self.result(targets, *self.fail_with)
        stopped = []
        for name, target in targets.items():
            limit = self.blocked.get(name)
            if limit is not None and (target - limit) * (self.joints[name] - limit) <= 0:
                target, stopped = limit, stopped + [name]  # the joint meets the obstacle
            self.joints[name] = target
        if stopped:
            return self.result(targets, self.blocked_status, 'target not reached: %s' % ', '.join(stopped))
        return self.result(targets)

    def move_cartesian(self, arm, position, quaternion):
        if arm not in self.poses:
            raise ValueError('unknown arm %r' % arm)
        if self.fail_with:
            return self.result({}, *self.fail_with)
        self.poses[arm] = {'position': position, 'quaternion': quaternion}
        return self.result({})

    def result(self, joints, status='succeeded', message='ok'):
        return {'success': status == 'succeeded', 'status': status, 'message': message,
                'final': {name: self.joints[name] for name in joints}}


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


class _Handler(BaseHTTPRequestHandler):
    def _reply(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        robot, url = self.server.robot, urlparse(self.path)
        robot.requests.append(('GET', url.path, None))
        arm = parse_qs(url.query).get('arm', [''])[0]
        if url.path == '/joint_states':
            self._reply({'joints': dict(robot.joints)})
        elif url.path == '/tool_pose' and arm in robot.poses:
            self._reply(dict(robot.poses[arm], arm=arm, frame='base'))
        elif url.path == '/tool_pose':
            self._reply({'error': 'unknown arm %r' % arm}, 400)
        else:
            self._reply({'error': 'not found'}, 404)

    def do_POST(self):
        robot = self.server.robot
        raw = self.rfile.read(int(self.headers.get('Content-Length') or 0))
        fields = {'/move_joints': {'targets'}, '/move_cartesian': {'arm', 'position', 'quaternion'}}
        if self.path not in fields:
            return self._reply({'error': 'not found'}, 404)
        if self.headers.get_content_type() != 'application/json':
            return self._reply({'error': 'a command needs Content-Type: application/json'}, 415)
        body = json.loads(raw)
        robot.requests.append(('POST', self.path, body))
        speed = body.get('speed_scale', 1.0)
        numbers = list(body.get('targets', {}).values()) + body.get('position', []) + body.get('quaternion', [])
        if set(body) - {'speed_scale'} != fields[self.path] or not all(map(_is_number, numbers)):
            return self._reply({'error': 'missing, unknown or non-finite field'}, 400)
        if not (_is_number(speed) and 0 < speed <= 1):
            return self._reply({'error': 'speed_scale must be above 0 and at most 1'}, 400)
        try:
            if self.path == '/move_joints':
                return self._reply(robot.move_joints(body['targets']))
            return self._reply(robot.move_cartesian(body['arm'], body['position'], body['quaternion']))
        except ValueError as err:
            return self._reply({'error': str(err)}, 400)

    def log_message(self, *args):  # keep the test output quiet
        pass


class FakeMotionTest(unittest.TestCase):
    """A test case with its own fake robot; AIWORKER_SCENE_URL points the skills at it."""

    def setUp(self):
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), _Handler)
        self.server.robot = self.robot = FakeRobot()
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url = 'http://127.0.0.1:%d' % self.server.server_address[1]
        self.set_scene_url(self.url)

    def set_scene_url(self, url):
        """Point the skills at `url` until the test ends."""
        old = os.environ.get('AIWORKER_SCENE_URL')
        os.environ['AIWORKER_SCENE_URL'] = url
        self.addCleanup(lambda: os.environ.pop('AIWORKER_SCENE_URL', None) if old is None
                        else os.environ.__setitem__('AIWORKER_SCENE_URL', old))
