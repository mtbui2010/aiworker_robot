"""Go-to moves in several clipped steps: the skills' answer to a service that clips every request.

The robot service cuts each command down to one step (0.1 rad / 0.02 m) and reports the cut move as not reached
(status `aborted`, `clipped` true, with `start` = where the move began and `stops` = the stops it has seen). A skill that wants
a far target therefore asks again, each request going through the service and its safety layer UNCHANGED (the clip and the
limits are never bypassed here), until:
  - the target is reached (the last step succeeds),
  - a step is refused, stopped (Stop, disarm, emergency stop), or fails: that reply is returned as it is, with the
    service's own reason, and no further step is sent,
  - the Stop button was pressed between two steps (the service counts stops in /safety; nothing runs to be cancelled then),
  - a step makes no progress: a blocked failure (never an endless loop),
  - the time budget ends: the move is `in_progress` (not an error), with the reached `fraction` of the way.
A move that fits one step is one request and nothing else: the stepper reads nothing before it sends.
A reply is the dict of MotionClient._reply, plus `steps` (requests made), `fraction` (share of the way, 1.0 = there),
`start` (a move that was cut) and, for a move that stopped at the budget, `partial` true.
"""
import math
import time

from robot_body.skill.client import ServiceError

BUDGET_S = 120.0  # a move that is still under way after this many seconds is reported as in progress
MAX_STEPS = 400  # the most requests one move makes (the budget is the usual end)
MIN_PROGRESS = 1e-3  # a clipped step that gains less than this share of the way made no progress
SMALL_JOINT_MOVE = 0.005  # rad or m: a joint asked to move less than this is not counted in the share
ROTATION_WEIGHT_M = 0.1  # a line's share counts one radian of turning as this many metres of travel
HOLD_MOTION_M = 0.001  # a close that moved this far and stopped short holds something (the service's grip_motion_m)
IN_PROGRESS = 'in_progress'


def go_joints(client, targets, scale=1.0, budget_s=None):
    """Move named joints (not the grippers) to `targets` {joint: rad or m} in as many steps as it takes."""

    def share(reply, start):
        return joint_fraction(start, targets, reply['final'])

    return _repeat(client, lambda: client.move_joints(targets, scale), share, budget_s)


def go_cartesian(client, arm, position, quaternion, scale=1.0, budget_s=None, start=None):
    """Move one tool along a straight line to a pose (base frame), in as many requests as it takes.

    `start` = the tool pose {'position', 'quaternion'} before the move, when the caller has read it (it costs nothing then);
    without it the share counts from the pose after the first step."""
    origin = [start]  # the pose the share is counted from; set at the first cut step when the caller gave none

    def share(reply, _joints_start):
        now = client.tool_pose(arm)  # the line's share is judged on the tool, not on the joints
        if origin[0] is None:  # no start given: the way is counted from here, this step is taken as it is
            origin[0] = now
            return None
        return line_fraction(origin[0]['position'], origin[0]['quaternion'], position, quaternion,
                             now['position'], now['quaternion'])

    return _repeat(client, lambda: client.move_cartesian(arm, position, quaternion, scale), share, budget_s)


def go_gripper(client, name, width_m, scale=1.0, budget_s=None):
    """Open or close one gripper to an opening in m, in as many steps as it takes; `final` is {name: width}."""

    def share(reply, start):
        return _width_fraction(start.get(name), width_m, reply['final'].get(name))

    reply = _repeat(client, lambda: client.move_gripper(name, width_m, scale), share, budget_s)
    return _held_something(reply, name, width_m)


# ----- the shares of the way -----
def joint_fraction(start, targets, now):
    """Share (0..1) of the way from `start` to `targets` that `now` has covered: the worst joint counts.

    All three are {joint: value}; a joint with no reading, or asked to move less than SMALL_JOINT_MOVE, is left out."""
    left = [abs(targets[name] - now[name]) / abs(targets[name] - start[name])
            for name in targets if name in start and name in now and abs(targets[name] - start[name]) >= SMALL_JOINT_MOVE]
    return 0.0 if not left else min(1.0, max(0.0, 1.0 - max(left)))


def _width_fraction(start, target, now):
    """Share of the way of a gripper from `start` to `target` (widths, m); 0 when the reply names no width."""
    if start is None or now is None or abs(target - start) < 1e-9:
        return 0.0
    return min(1.0, max(0.0, 1.0 - abs(target - now) / abs(target - start)))


def line_fraction(start_position, start_quaternion, target_position, target_quaternion, now_position, now_quaternion):
    """Share (0..1) of a straight line covered: position in m, a turn counted as ROTATION_WEIGHT_M per radian."""
    whole = _distance(start_position, start_quaternion, target_position, target_quaternion)
    if whole < 1e-9:  # nothing to cover
        return 1.0
    left = _distance(now_position, now_quaternion, target_position, target_quaternion)
    return min(1.0, max(0.0, 1.0 - left / whole))


def _distance(position, quaternion, other_position, other_quaternion):
    """Travel in m between two poses: the straight distance plus the turn weighted by ROTATION_WEIGHT_M."""
    straight = math.dist(position, other_position)
    dot = abs(sum(a * b for a, b in zip(quaternion, other_quaternion)))  # |q.q'| = cos(half the turn)
    return straight + ROTATION_WEIGHT_M * 2.0 * math.acos(min(1.0, dot))


# ----- the loop -----
def _was_clipped(reply):
    """True for a step the service cut down to its limit: the target is not reached yet, nothing went wrong."""
    return reply['success'] is not True and reply['status'] == 'aborted' and bool(reply.get('clipped'))


def _stop_pressed(client, stops_then):
    """True when the service has counted a stop since `stops_then` (its count at the start of the FIRST step of the move).

    A stop that lands between two steps cancels nothing (no goal runs) and leaves the robot armed, so the next step would
    start. The baseline is kept for the whole move: a step is stamped with the count at ITS start, so a stop that came
    after one /safety read would sit inside the next step's stamp and never be seen if each step were the baseline.
    A service with no such count (the BG2 sim's) never says so."""
    if stops_then is None:
        return False
    try:
        return client.fetch('/safety', None, ('stops',))['stops'] != stops_then
    except (ServiceError, AttributeError, KeyError):  # no route, or a service that does not count
        return False


def _repeat(client, send, share_of, budget_s):
    """Send until the target is reached, a step does not simply continue, no progress is made, or the budget ends."""
    budget = BUDGET_S if budget_s is None else budget_s
    started, steps, reached, start = time.monotonic(), 0, 0.0, None
    stops_then = None  # the service's stop count when the move began (the first step's stamp), kept for the whole move
    try:
        return _repeat_steps(client, send, share_of, budget, started, steps, reached, start, stops_then)
    finally:
        _hand_over_stops(client, None)  # the token belongs to this move only


def _hand_over_stops(client, stops_then):
    """Give the client the stop count the next step must still see (its requests then carry `after_stops`)."""
    try:
        client.after_stops = stops_then
    except AttributeError:  # a client that takes no attributes: the between-step read alone guards the move
        pass


def _repeat_steps(client, send, share_of, budget, started, steps, reached, start, stops_then):
    """The loop of _repeat (the stop token is cleared by the caller)."""
    while True:
        reply = send()
        steps += 1
        if not _was_clipped(reply):  # arrived, refused, stopped or failed: the service's own answer
            return _with_start(dict(reply, steps=steps, fraction=1.0 if reply['success'] else reached), start)
        share = None  # None: the start is not known, this step is taken as progress and the way is counted from here
        if start is None:
            start = reply.get('start')  # where the move began: the real service says
        if start is None:
            start = reply['final']
        else:
            share = share_of(reply, start)
        if share is not None and share < reached + MIN_PROGRESS:  # a clipped step must get closer
            return _with_start(_stalled(reply, steps, reached), start)
        reached = reached if share is None else share
        if stops_then is None:
            stops_then = reply.get('stops')  # taken once, from the first cut step
            _hand_over_stops(client, stops_then)  # every later step carries it: a Stop between read and send is caught
        if _stop_pressed(client, stops_then):  # the Stop button, between two steps
            return _with_start(_pressed_stop(reply, steps, reached), start)
        if time.monotonic() - started >= budget or steps >= MAX_STEPS:
            return _with_start(_in_progress(reply, steps, reached, budget), start)


def _with_start(reply, start):
    """The reply, with where the move began when it was cut (a move that fitted one step has no start)."""
    return dict(reply, start=start) if start else reply


def _pressed_stop(reply, steps, reached):
    """The reply of a move whose next step was not sent because the Stop button was pressed after the last one."""
    return dict(reply, success=False, status='canceled', code='cancelled', steps=steps, fraction=reached, clipped=False,
                message='cancelled: the Stop button was pressed after step %d, no further step was sent' % steps)


def _stalled(reply, steps, reached):
    """The failure of a move whose clipped step gained nothing."""
    words = 'target not reached: no progress on step %d (%d%% of the way); the robot did not move closer' \
        % (steps, round(reached * 100))
    return dict(reply, success=False, status='aborted', code='blocked', message=words, steps=steps, fraction=reached,
                clipped=False)


def _in_progress(reply, steps, reached, budget):
    """The reply of a move that is under way when the time budget ends: not an error, a share of the way."""
    words = 'in progress: %d%% of the way after %d steps, stopped at the %g s time budget; run it again to go on' \
        % (round(reached * 100), steps, budget)
    return dict(reply, success=False, status=IN_PROGRESS, code='timeout', message=words, steps=steps,
                fraction=reached, partial=True, clipped=False)


def _held_something(reply, name, target):
    """A close whose last step moved nothing but whose steps moved before it stopped on something: holding it.

    The service judges one step; a step that begins at the object moves less than its own limit, so it says
    `target not reached`. The close as a whole moved, so it is the same success the service gives for one step."""
    if reply['success'] or reply['status'] != 'aborted' or reply['code'] != 'blocked' or reply.get('partial'):
        return reply
    start, final = reply.get('start', {}).get(name), reply['final'].get(name)  # `start` only when a step was cut
    if start is None or final is None or target >= start or start - final < HOLD_MOTION_M:
        return reply
    return dict(reply, success=True, status='succeeded', code='', message='holding something', blocked=True)
