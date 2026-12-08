"""Base skill of the REAL robot service (aiworker_robot/real): move the swerve base by a small relative amount.

`move_base` turns "0.1 m forward" into several capped steps and sends each to POST /base/move. The service is the judge: it needs
Arm, holds the base to its speed caps, stops it at 0.4 m of the lidar and when the agent's Stop is pressed. The skill takes the
caps from the service (GET /base/state), so that it never asks for more than the service allows and never repeats the number.
Only relative moves exist for now; a goal in the map (absolute) comes with navigation.
"""
import math

from ._common import SkillError, answer, fail, number, skill, speed_scale
from ._motion_client import MotionClient, cancel_requested

STEP_S = 1.0  # one call of the service moves for at most this long, so that a Stop or an obstacle is met within a second
MAX_DISTANCE_M = 1.0  # a relative move is a small amount: a typo must not send the robot across the hall (assumed)
MAX_TURN_DEG = 90.0  # ... nor turn it round and round (assumed)
KEYS = ('dx', 'dy', 'drz')


@skill
def move_base(node=None, dx=0.0, dy=0.0, drz=0.0, speed=1.0):
    """Move the base by dx m forward (back when negative), dy m to the left, turn drz degrees to the left (right when negative).

    A translation runs first, then the turn; each is cut into steps of at most one second at the service's caps (times `speed`,
    a fraction in (0, 1]). Stops at the first step that does not succeed and says how far the base got."""
    asked = {'dx': number(dx, 'dx'), 'dy': number(dy, 'dy'), 'drz': number(drz, 'drz')}
    scale = speed_scale(speed)
    if not any(asked.values()):
        raise SkillError('nothing to move: give dx (m forward), dy (m left) or drz (degrees left)')
    if math.hypot(asked['dx'], asked['dy']) > MAX_DISTANCE_M or abs(asked['drz']) > MAX_TURN_DEG:
        raise SkillError('a relative move is at most %g m and %g deg: use several' % (MAX_DISTANCE_M, MAX_TURN_DEG))
    client = MotionClient()
    limits = client.base_state()['limits']
    done = {'dx': 0.0, 'dy': 0.0, 'drz': 0.0}  # what the base measured itself to have moved, in the frame it started in
    for velocity, seconds in _steps(asked, limits, scale):
        if cancel_requested():
            return _stopped('the agent was stopped', asked, done)
        reply = client.base_move(*velocity, seconds)
        moved = reply['data'].get('moved') or {}
        done['dx'] += moved.get('dx', 0.0)
        done['dy'] += moved.get('dy', 0.0)
        done['drz'] += math.degrees(moved.get('dyaw', 0.0))
        if not reply['success']:
            return _failed(reply, asked, done)
    return answer(True, 'move_base done: %s' % _words(done), asked=asked, moved=_rounded(done))


def _steps(asked, limits, scale):
    """[((vx, vy, wz), seconds)]: the translation, then the turn, each at the cap times `scale` in steps of at most STEP_S."""
    steps = []
    distance = math.hypot(asked['dx'], asked['dy'])
    if distance:
        speed = limits['max_linear_m_s'] * scale
        count = math.ceil(distance / speed / STEP_S - 1e-9)
        steps += [((speed * asked['dx'] / distance, speed * asked['dy'] / distance, 0.0), distance / speed / count)] * count
    angle = math.radians(abs(asked['drz']))
    if angle:
        rate = limits['max_angular_rad_s'] * scale
        count = math.ceil(angle / rate / STEP_S - 1e-9)
        steps += [((0.0, 0.0, math.copysign(rate, asked['drz'])), angle / rate / count)] * count
    return steps


def _failed(reply, asked, done):
    """The skill's failure for a step the service did not complete; the code is the service's (blocked, software, ...)."""
    message = 'move_base stopped (%s): %s; moved so far: %s' % (reply['status'], reply['message'], _words(done))
    return fail(reply.get('code') or 'hw_fault', message, asked=asked, moved=_rounded(done), status=reply['status'])


def _stopped(why, asked, done):
    return fail('cancelled', 'move_base stopped: %s; moved so far: %s' % (why, _words(done)), asked=asked, moved=_rounded(done))


def _rounded(done):
    return {key: round(value, 4) for key, value in done.items()}


def _words(done):
    return '%.3f m forward, %.3f m left, %.1f deg left' % (done['dx'], done['dy'], done['drz'])
