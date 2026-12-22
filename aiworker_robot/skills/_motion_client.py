"""MotionClient: the robot service of the scene server (robot_body's unified HTTP API).

The HTTP, cancel and failure handling are robot_body.skill's (its docs/api_contract.md, C rows). Moves go through
POST /command and the state comes from GET /state; the one route of the old API still used is GET /tool_pose (the
unified API has no tool pose). Units: rad, m, quaternion (x, y, z, w), frame "base"; gripper widths in m, the finger
joint readings in rad (mapped with the profile's facts).
A move blocks until the service has judged it: the reply says what happened with the service's own `status` and
`code`. Anything else that goes wrong is MotionError.
"""
import copy
import os
import threading
import urllib.parse
import uuid

from robot_body.skill.client import CANCEL_POLL_S, ServiceClient, ServiceError
from robot_body.skill.inproc import InProcessClient
from robot_body.skill.motion_agent import AGENT_NAME
from robot_body.skill.stop import StopFlags, agent_modules_from

DEFAULT_SCENE_URL = 'http://127.0.0.1:9011'  # SCENE_PORT of the humble release (sim/docker/ros/humble.env)
READ_TIMEOUT_S = 10  # state and tool pose answer at once
# longer than the service's own deadline of the slowest move (a full arm turn at speed 0.1: about 270 s),
# so that it is the service that gives up and stops the robot
MOVE_TIMEOUT_S = 600
CALLER = 'aiworker-skills'  # how these commands show in the service log
NO_MOTION_HINT = ' (is the scene server running with MOTION=1?)'
FINGER_JOINTS = {'left': 'gripper_l_joint1', 'right': 'gripper_r_joint1'}

MotionError = ServiceError  # the robot service could not be asked, refused the request or answered nonsense


def scene_url():
    """Base URL of the scene server; AIWORKER_SCENE_URL overrides the default."""
    return os.environ.get('AIWORKER_SCENE_URL', DEFAULT_SCENE_URL).rstrip('/')


def _run_control():
    from robot_agent.core import run_control  # noqa: PLC0415  (outside robot_agent: ImportError)
    return run_control


def _estop():
    from robot_agent.core import estop  # noqa: PLC0415  (a robot_agent may have no software e-stop)
    return estop


FLAGS = StopFlags(agent_modules_from(_run_control, _estop))  # the agent's Stop and emergency stop
cancel_requested = FLAGS.cancel_requested  # True once the agent's run was asked to stop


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


class MotionClient(ServiceClient):
    """The shared client, set up for the AI Worker's scene server."""

    def __init__(self, url=None, read_timeout_s=READ_TIMEOUT_S, move_timeout_s=MOVE_TIMEOUT_S,
                 noun='motion server', hint_404=NO_MOTION_HINT):
        # the same server serves the motion, the scene and the cameras
        super().__init__(url or scene_url(), caller=CALLER, noun=noun, hint_404=hint_404, flags=FLAGS,
                         read_timeout_s=read_timeout_s, command_timeout_s=move_timeout_s, poll_s=CANCEL_POLL_S)

    def _cancel_requested(self):
        return cancel_requested()  # looked up at call time: tests replace it

    # ----- reads -----
    def joint_state(self):
        """JointState: every joint and both finger joints, with what the resting grippers were told."""
        state = self.state()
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

    # ----- the base of the real service (docs/real_robot.md, "The base"); the sim's scene server has no such routes -----
    def base_state(self):
        """GET /base/state: pose, velocity, limits (the service's caps), armed, ..."""
        return self._expect(self._request('/base/state'), ('pose', 'velocity', 'limits', 'armed'))

    def base_move(self, vx, vy, wz, duration_s):
        """One velocity with a duration to its end (POST /base/move), the agent's Stop watched; the reply of `_move` plus `data`."""
        refused = self.flags.refusal(self.refused_device) if self.flags else None
        if refused:  # POSTed while stopped, the robot would move first and be cancelled after
            return dict(self._reply(refused), data=refused['data'])
        body = {'vx': vx, 'vy': vy, 'wz': wz, 'duration_s': duration_s}
        result = self._result(self._watched_route('/base/move', body))
        return dict(self._reply(result), data=result['data'])

    def _watched_route(self, path, body):
        """POST `body` to a route of the robot's own in a thread, sending POST /cancel once when the agent's Stop is pressed."""
        outcome, command_id = {}, uuid.uuid4().hex

        def send():
            try:
                self._named.id = command_id  # of the sender thread, which ends with the request
                outcome['reply'] = self._request(path, body, self.command_timeout_s)
            except Exception as exc:  # noqa: BLE001  (raised again in the caller's thread)
                outcome['error'] = exc

        sender = threading.Thread(target=send, daemon=True, name='service-base-move')
        sender.start()
        cancelled = False
        while sender.is_alive():  # poll the Stop while the move runs
            sender.join(self.poll_s)
            if not cancelled and sender.is_alive() and self._cancel_requested():
                cancelled = True  # once: the move's own answer is awaited either way
                self._cancel_quietly(command_id)
        if 'error' in outcome:
            raise outcome['error']
        return outcome['reply']

    # ----- moves: every reply is {success, status, message, code, final, blocked, clipped} -----
    def move_joints(self, targets, speed_scale=1.0):
        """Move the named joints (not the grippers) to their targets."""
        return self._move('joints', 'move', {'targets': dict(targets), 'speed_scale': speed_scale})

    def move_cartesian(self, arm, position, quaternion, speed_scale=1.0):
        """Move one tool to a pose on a straight line."""
        return self._move('joints', 'move_linear', {'arm': arm, 'position': list(position),
                                                    'quaternion': list(quaternion), 'speed_scale': speed_scale})

    def move_gripper(self, name, width_m, speed_scale=1.0):
        """Open the gripper of one arm to a width in m; `final` is {name: width in m}."""
        return self._move('gripper', 'move', {'name': name, 'width': width_m, 'speed_scale': speed_scale})

    def _move(self, capability, command, params):
        after_stops = getattr(self, 'after_stops', None)  # set by _stepper for the later steps of one move
        if after_stops is not None:  # the service refuses the step when a Stop was counted since then
            params = dict(params, after_stops=after_stops)
        reply = self._reply(self.command(capability, command, params))
        if reply['status'] == 'unsupported':  # the background scene serves cameras only
            reply['message'] += NO_MOTION_HINT
        return reply

    @staticmethod
    def _reply(result):
        """A unified Result (its keys already checked) as the skills read it."""
        reply = {'success': result['ok'] is True, 'status': result['status'], 'message': result['msg'],
                 'code': result['code'], 'final': result['final'], 'blocked': bool(result['data'].get('blocked'))}
        if result['data'].get('clipped'):  # cut to the service's step: the target is not reached yet (only then the key)
            reply['clipped'] = True
            for key in ('start', 'stops'):  # where the move began and the stops seen, for the stepper (the real service)
                if key in result['data']:
                    reply[key] = result['data'][key]
        return reply


class InProcessMotionClient(MotionClient, InProcessClient):
    """MotionClient whose requests are a function call into this process's own motion service."""

    def __init__(self, dispatch, read_timeout_s=READ_TIMEOUT_S, move_timeout_s=MOVE_TIMEOUT_S,
                 noun='motion server', hint_404=NO_MOTION_HINT):
        InProcessClient.__init__(self, dispatch, caller=CALLER, noun=noun, hint_404=hint_404, flags=FLAGS,
                                 read_timeout_s=read_timeout_s, command_timeout_s=move_timeout_s, poll_s=CANCEL_POLL_S)


_DISPATCH = None  # the in-process service of this process (aiworker_robot/real/inproc.py); None = HTTP


def use_dispatch(dispatch):
    """Make every client of this process talk to `dispatch`; None goes back to HTTP."""
    global _DISPATCH
    _DISPATCH = dispatch


def make_client(**options):
    """A client of this process's motion service: a call into the one it runs itself, else HTTP."""
    return MotionClient(**options) if _DISPATCH is None else InProcessMotionClient(_DISPATCH, **options)


def motion(node=None, **options):
    """The client of node.agents['safe_motion']; a new one without a node or agent (CLI, tests).

    `options` (noun, hint_404, read_timeout_s) apply to a copy: the agent's client stays as it is."""
    agent = (getattr(node, 'agents', None) or {}).get(AGENT_NAME)
    client = getattr(agent, 'client', None)
    if client is None:
        return make_client(**options)
    if options:
        client = copy.copy(client)
        for name, value in options.items():
            setattr(client, name, value)
    return client
