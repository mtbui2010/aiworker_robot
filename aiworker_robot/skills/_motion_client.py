"""MotionClient: the robot service of the scene server (robot_body's unified HTTP API); stdlib only.

Moves go through POST /command and the state comes from GET /state; the one route of the old API still used is
GET /tool_pose (the unified API has no tool pose). Units: rad, m, quaternion (x, y, z, w), frame "base";
gripper widths in m, the finger joint readings in rad (mapped with the profile's facts).
A move blocks until the service has judged it: the reply says what happened with the service's own `status` and
`code`. Anything else that goes wrong is MotionError.
"""
import http.client
import json
import socket
import threading
import urllib.error
import urllib.parse
import urllib.request

from .scene import scene_url

READ_TIMEOUT_S = 10  # state and tool pose answer at once
# longer than the service's own deadline of the slowest move (a full arm turn at speed 0.1: about 270 s),
# so that it is the service that gives up and stops the robot
MOVE_TIMEOUT_S = 600
CALLER = 'aiworker-skills'  # how these commands show in the service log
CANCEL_POLL_S = 0.2  # how often a running command looks at the agent's Stop
FINGER_JOINTS = {'left': 'gripper_l_joint1', 'right': 'gripper_r_joint1'}


class MotionError(RuntimeError):
    """The robot service could not be asked, refused the request or answered nonsense."""


class JointState(dict):
    """{joint name: position}. `commands` = {joint: commanded target} of the joints at rest; None = not reported."""

    def __init__(self, joints, commands=None):
        super().__init__(joints)
        self.commands = commands


def finger_angle(width_m):
    """The finger joint value (rad) of a gripper opening in m."""
    # imported here: _robot_data imports _common, which imports this module (the pack's adapter imports us first)
    from . import _robot_data  # noqa: PLC0415

    closed_mm, open_mm = _robot_data.fact('grippers.opening_mm')
    at_open = _robot_data.fact('grippers.joint_at_open_rad')
    at_closed = _robot_data.fact('grippers.joint_at_closed_rad')
    return at_closed + (at_open - at_closed) * (width_m * 1000.0 - closed_mm) / (open_mm - closed_mm)


def cancel_requested():
    """True once the agent's current run was asked to stop; False outside robot_agent."""
    try:
        from robot_agent.core.run_control import cancel_requested as asked  # noqa: PLC0415
    except ImportError:
        return False
    return asked()


def refused_before_send():
    """The Result of a command that must not be sent: the agent's emergency stop is latched, or its run was cancelled.
    None when it may go out (also outside robot_agent)."""
    try:
        from robot_agent.core import run_control  # noqa: PLC0415
    except ImportError:
        return None
    try:
        from robot_agent.core import estop  # noqa: PLC0415
        latched = estop.latched()
    except ImportError:  # a robot_agent without a software emergency stop
        latched = False
    if latched:
        status, code, words = 'estopped', 'estop', 'the emergency stop is latched; clear it first'
    elif run_control.cancel_requested():
        status, code, words = 'canceled', 'cancelled', 'cancelled'
    else:
        return None
    return {'ok': False, 'status': status, 'code': code, 'msg': 'not sent: ' + words, 'final': {}, 'data': {}}


class MotionClient:
    def __init__(self, url=None, read_timeout_s=READ_TIMEOUT_S, move_timeout_s=MOVE_TIMEOUT_S):
        self.url = (url or scene_url()).rstrip('/')  # same server as the scene and cameras
        self.read_timeout_s, self.move_timeout_s = read_timeout_s, move_timeout_s

    # ----- reads -----
    def joint_state(self):
        """JointState: every joint and both finger joints, with what the resting grippers were told."""
        state = self._expect(self._request('/state'), ('joints', 'gripper'))
        joints, commands = dict(state['joints']), {}
        for name, finger in FINGER_JOINTS.items():
            gripper = state['gripper'].get(name)
            if gripper is None:
                continue
            joints[finger] = finger_angle(gripper['width'])
            if 'commanded_width' in gripper:  # absent while the gripper moves
                commands[finger] = finger_angle(gripper['commanded_width'])
        return JointState(joints, commands or None)

    def tool_pose(self, arm):
        """{'position': [x, y, z], 'quaternion': [x, y, z, w]} of one arm's tool in the base frame."""
        path = '/tool_pose?' + urllib.parse.urlencode({'arm': arm})
        return self._expect(self._request(path), ('position', 'quaternion'))

    # ----- moves: every reply is {success, status, message, code, final, blocked} -----
    def move_joints(self, targets, speed_scale=1.0):
        """Move the named joints (not the grippers) to their targets."""
        return self._command('joints', 'move', {'targets': dict(targets), 'speed_scale': speed_scale})

    def move_cartesian(self, arm, position, quaternion, speed_scale=1.0):
        """Move one tool to a pose on a straight line."""
        return self._command('joints', 'move_linear', {'arm': arm, 'position': list(position),
                                                       'quaternion': list(quaternion), 'speed_scale': speed_scale})

    def move_gripper(self, name, width_m, speed_scale=1.0):
        """Open the gripper of one arm to a width in m; `final` is {name: width in m}."""
        return self._command('gripper', 'move', {'name': name, 'width': width_m, 'speed_scale': speed_scale})

    def cancel(self):
        """Stop what is running."""
        return self._reply(self._request('/cancel', {}, self.read_timeout_s))

    def estop(self):
        return self._reply(self._request('/estop', {}, self.read_timeout_s))

    def estop_clear(self):
        return self._reply(self._request('/estop/clear', {}, self.read_timeout_s))

    def capabilities(self):
        return self._expect(self._request('/capabilities'), ('backend', 'provides'))

    def health(self):
        return self._expect(self._request('/health'), ('ok', 'unsupported'))

    def _command(self, capability, command, params):
        body = {'capability': capability, 'command': command, 'params': params}
        # nothing is POSTed while stopped: the service would move first and be cancelled after
        reply = self._reply(refused_before_send() or self._send_command(body))
        if reply['status'] == 'unsupported':  # the background scene serves cameras only
            reply['message'] += ' (is the scene server running with MOTION=1?)'
        return reply

    def _send_command(self, body):
        """POST /command while watching the agent's Stop: when it is pressed, POST /cancel and still await the
        command's answer, so the skill reports what the robot really did."""
        outcome = {}

        def send():
            try:
                outcome['reply'] = self._request('/command', body, self.move_timeout_s)
            except Exception as exc:  # noqa: BLE001  (raised again in the caller's thread)
                outcome['error'] = exc

        sender = threading.Thread(target=send, daemon=True, name='service-command')
        stopped, canceled = cancel_requested, False
        sender.start()
        while sender.is_alive():
            sender.join(CANCEL_POLL_S)
            if not canceled and sender.is_alive() and stopped():
                canceled = True
                self._cancel_quietly('/command')
        if 'error' in outcome:
            raise outcome['error']
        return outcome['reply']

    def _reply(self, result):
        """A unified Result as the skills read it."""
        result = self._expect(result, ('ok', 'status', 'code', 'msg', 'final', 'data'))
        return {'success': result['ok'] is True, 'status': result['status'], 'message': result['msg'],
                'code': result['code'], 'final': result['final'], 'blocked': bool(result['data'].get('blocked'))}

    # ----- HTTP -----
    def _request(self, path, body=None, timeout=None):
        """GET `path`, or POST `body` as JSON; returns the decoded reply."""
        timeout = timeout or self.read_timeout_s
        try:
            # allow_nan=False: a NaN target must never leave this process
            data = None if body is None else json.dumps(body, allow_nan=False).encode()
            # the service refuses a command without the JSON content type
            request = urllib.request.Request(self.url + path, data=data,
                                             headers={'Content-Type': 'application/json', 'X-Caller': CALLER})
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.loads(response.read().decode('utf-8'))
        except urllib.error.HTTPError as exc:  # the server refused: pass on its words
            # 404 = the server lacks the route: an old scene server, or a wrong URL
            hint = ' (is the scene server running with MOTION=1?)' if exc.code == 404 else ''
            raise MotionError('%s refused (%d): %s%s' % (path, exc.code, _error_text(exc), hint)) from exc
        except socket.timeout as exc:  # sent, but no answer: the move is not known to be over
            self._cancel_quietly(path)
            raise MotionError('no reply from %s%s in %g s; a cancel was sent, check that the robot stands still'
                              % (self.url, path, timeout)) from exc
        except (OSError, http.client.HTTPException) as exc:  # down, refused, cut off
            raise MotionError('motion server not reachable at %s: %s' % (self.url, exc)) from exc
        except ValueError as exc:  # a bad URL, a NaN to send, or a reply that is not JSON
            raise MotionError('%s: bad request or reply: %s' % (path, exc)) from exc

    def _cancel_quietly(self, path):
        if path != '/command':  # only a command can leave the robot moving
            return
        try:
            self.cancel()
        except MotionError:
            pass  # the first error is the one to report

    @staticmethod
    def _expect(reply, keys):
        """The reply, if it is an object with every key; else MotionError."""
        if not isinstance(reply, dict) or any(key not in reply for key in keys):
            raise MotionError('unexpected reply from the motion server: %.200r' % (reply,))
        return reply


def _error_text(exc):
    """The "error" field of an error reply, else the HTTP reason."""
    try:
        return json.loads(exc.read().decode('utf-8'))['error']
    except (OSError, ValueError, KeyError, TypeError):
        return exc.reason
