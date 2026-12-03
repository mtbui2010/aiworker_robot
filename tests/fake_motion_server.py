"""A fake of the robot service as the skills see it (GET /state, /tool_pose, POST /command), for the skill tests.

It keeps joint positions and tool poses in memory: a move "arrives" at once. Switches let a test make a move
fail or stop a joint short (a gripper on an object). Like the real service it rejects a target past a limit
(test_skill_service.py checks the skills against the real one). `posts('/move_joints')` and
`posts('/move_cartesian')` list the accepted moves in joint terms, gripper widths as finger angles; `received`
holds every POST, so "nothing moved" can mean nothing was even asked for.
"""
import json
import math
import os
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import yaml

ARM_SIDES = {'left': 'l', 'right': 'r'}
JOINTS = (['lift_joint', 'head_joint1', 'head_joint2']
          + ['arm_%s_joint%d' % (side, i) for side in 'lr' for i in range(1, 8)]
          + ['gripper_l_joint1', 'gripper_r_joint1'])
FINGERS = {arm: 'gripper_%s_joint1' % side for arm, side in ARM_SIDES.items()}
PROFILE = yaml.safe_load((Path(__file__).resolve().parents[1] / 'profile' / 'ffw_bg2.yaml').read_text())
LIMITS = {j['name']: (j['lower']['value'], j['upper']['value']) for j in PROFILE['joints']}
MAX_WIDTH = 0.1076  # m, fully open
CLOSED_RAD = 1.1    # finger angle when closed; 0 = open
SLACK = 0.002
MIN_MOTION = 0.001  # m a close must have travelled to count as holding something


def angle_of(width):
    return CLOSED_RAD * (1.0 - width / MAX_WIDTH)


def width_of(angle):
    return MAX_WIDTH * (1.0 - angle / CLOSED_RAD)


def result(status, msg='', code='', final=None, data=None):
    """The unified Result body."""
    return {'ok': status == 'succeeded', 'status': status, 'code': code, 'msg': msg, 'final': dict(final or {}),
            'device': 'fake', 'data': dict(data or {})}


class Rejected(Exception):
    def __init__(self, code, msg):
        super().__init__(msg)
        self.code, self.msg = code, msg


class FakeRobot:
    """The state behind the fake service."""

    def __init__(self):
        self.joints = {name: 0.0 for name in JOINTS}
        self.poses = {arm: {'position': [0.3, 0.2 if arm == 'left' else -0.2, 0.9],
                            'quaternion': [0.0, 0.0, 0.0, 1.0]} for arm in ARM_SIDES}
        self.requests = []  # (method, path, body or None) in arrival order
        self.received = []  # (path, raw bytes) of EVERY POST, also the ones refused afterwards
        self.moves = []     # (old route name, body) of every accepted command
        self.blocked = {}  # {joint: position it cannot pass}: the move stops there
        self.blocked_status = 'aborted'  # the status of a move that met an obstacle
        self.fail_with = None  # (status, message): every move fails without moving; 'unreachable' = rejected
        self.commands = None  # {finger joint: commanded angle} of the resting grippers; None = not reported

    def posts(self, path):
        """The bodies of every accepted move of one kind."""
        return [body for kind, body in self.moves if kind == path]

    def state(self):
        gripper = {}
        for arm, finger in FINGERS.items():
            gripper[arm] = {'width': self._width(self.joints[finger])}
            if self.commands and finger in self.commands:
                gripper[arm]['commanded_width'] = self._width(self.commands[finger])
        joints = {name: value for name, value in self.joints.items() if name not in FINGERS.values()}
        return {'t': 0.0, 'joints': joints, 'base': None, 'gripper': gripper}

    @staticmethod
    def _width(angle):
        return width_of(angle) if isinstance(angle, float) else angle  # a test may put nonsense there

    # ----- commands -----
    def command(self, capability, command, params):
        scale = params.get('speed_scale', 1.0)
        if not (_is_number(scale) and 0 < scale <= 1):
            raise Rejected('software', 'speed_scale must be in (0, 1]')
        if (capability, command) == ('joints', 'move'):
            return self._joints(params['targets'], scale)
        if (capability, command) == ('joints', 'move_linear'):
            return self._line(params, scale)
        if (capability, command) == ('gripper', 'move'):
            return self._gripper(params['name'], params['width'], scale)
        return result('unsupported', '%s/%s is not provided' % (capability, command), 'unsupported')

    @staticmethod
    def _inside(value, low, high, what):
        if not _is_number(value):
            raise Rejected('software', '%s must be a finite number' % what)
        if not low - SLACK <= value <= high + SLACK:
            raise Rejected('unreachable', '%s = %.4f is outside [%s, %s]' % (what, value, low, high))
        return min(max(value, low), high)

    def _failure(self, names):
        status, message = self.fail_with
        final = {name: self.joints[name] for name in names}
        if status == 'unreachable':
            return result('rejected', message, 'unreachable', final)
        return result(status, message, 'blocked' if status == 'aborted' else status, final)

    def _joints(self, targets, scale):
        unknown = sorted(set(targets) - set(self.joints) | set(targets) & set(FINGERS.values()))
        if unknown:
            raise Rejected('software', 'unknown joints %s' % unknown)
        targets = {name: self._inside(value, *LIMITS[name], name) for name, value in targets.items()}
        self.moves.append(('/move_joints', {'targets': targets, 'speed_scale': scale}))
        if self.fail_with:
            return self._failure(targets)
        stopped = []
        for name, target in targets.items():
            limit = self.blocked.get(name)
            if limit is not None and (target - limit) * (self.joints[name] - limit) <= 0:
                target, stopped = limit, stopped + [name]  # the joint meets the obstacle
            self.joints[name] = target
        final = {name: self.joints[name] for name in targets}
        if stopped:
            code = 'blocked' if self.blocked_status == 'aborted' else 'cancelled'
            return result(self.blocked_status, 'target not reached: %s' % ', '.join(stopped), code, final)
        return result('succeeded', 'at the target', final=final)

    def _line(self, params, scale):
        arm = params['arm']
        if arm not in self.poses:
            raise Rejected('software', 'unknown arm %r' % arm)
        pose = {'position': params['position'], 'quaternion': params['quaternion']}
        self.moves.append(('/move_cartesian', dict(pose, arm=arm, speed_scale=scale)))
        if self.fail_with:
            return self._failure(())
        self.poses[arm] = pose
        return result('succeeded', 'at the target')

    def _gripper(self, name, width, scale):
        if name not in FINGERS:
            raise Rejected('software', 'unknown gripper %r' % name)
        width = self._inside(width, 0.0, MAX_WIDTH, 'width')
        finger = FINGERS[name]
        target, before = angle_of(width), self.joints[finger]
        before_width = width_of(before)  # a robot whose reading is nonsense cannot answer a command at all
        self.moves.append(('/move_joints', {'targets': {finger: target}, 'speed_scale': scale}))
        if self.fail_with:
            return self._failure_gripper(name, finger)
        limit = self.blocked.get(finger)
        stopped = limit is not None and (target - limit) * (before - limit) <= 0
        self.joints[finger] = limit if stopped else target
        final = {name: width_of(self.joints[finger])}
        if not stopped:
            return result('succeeded', 'at the target', final=final)
        if self.blocked_status != 'aborted':
            return result(self.blocked_status, 'canceled', 'cancelled', final)
        closing = target > before  # the finger angle rises while closing
        if closing and before_width - final[name] >= MIN_MOTION:
            return result('succeeded', 'holding something', final=final, data={'blocked': True})
        return result('aborted', 'target not reached', 'blocked', final)

    def _failure_gripper(self, name, finger):
        status, message = self.fail_with
        return result(status, message, 'blocked' if status == 'aborted' else status,
                      {name: width_of(self.joints[finger])})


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
        if url.path == '/state':
            self._reply(robot.state())
        elif url.path == '/tool_pose' and arm in robot.poses:
            self._reply(dict(robot.poses[arm], arm=arm, frame='base'))
        elif url.path == '/tool_pose':
            self._reply({'error': 'unknown arm %r' % arm}, 400)
        else:
            self._reply({'error': 'not found'}, 404)

    def do_POST(self):
        robot = self.server.robot
        raw = self.rfile.read(int(self.headers.get('Content-Length') or 0))
        robot.received.append((self.path, raw))  # before any refusal
        if self.path != '/command':
            return self._reply({'error': 'not found'}, 404)
        if self.headers.get_content_type() != 'application/json':
            return self._reply({'error': 'send Content-Type: application/json'}, 415)
        body = json.loads(raw)
        robot.requests.append(('POST', self.path, body))
        try:
            return self._reply(robot.command(body['capability'], body['command'], body['params']))
        except Rejected as no:
            return self._reply(result('rejected', no.msg, no.code))
        except TypeError:  # a test made the joint readings nonsense: a server error, without a traceback in the log
            return self._reply({'error': 'the robot state is not readable'}, 500)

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
