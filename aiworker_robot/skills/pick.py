"""pick, place and the gripper check, built on find and the motion primitives.

Each skill is `skill(node=None, **params) -> {'isdone', 'ok', 'code', 'msg', ...}` and never raises. Distances are
metres in the base frame, angles degrees. The grasp geometry and its assumptions are data (configs/grasp.json) read by
_grasp.py. There is no force or contact sensing: "holding" means a close command stopped short on something
(_grasp.holds).
"""
import importlib
import time
from types import SimpleNamespace

from robot_body.skill.stop import MAY_MOVE_ON_CODES, STOP_CODES

from aiworker_robot.skills import _grasp, _places, _robot_data, _stance, _vision
from aiworker_robot.skills._common import card_model, fail, skill
from aiworker_robot.skills._motion_client import MotionError
from aiworker_robot.skills.find import body_of_held, find, held_by_text

# arm -> body pick took with it; only used to size a later place, never to decide whether a hand is full
_held = {}


def _robot(node):
    """The primitives for this run: on the agent's node, so that they reach the robot through its safe_motion agent."""
    robot = _primitives()
    if node is None:  # a bare call: the primitives as they are
        return robot
    client = importlib.import_module('aiworker_robot.skills._motion_client')

    def on_node(run):  # the calls below give None for the node
        return lambda _node=None, **params: run(node, **params)
    moves = {name: on_node(getattr(robot, name)) for name in ('arm_pose', 'movej', 'movel', 'grip', 'lift')}
    return SimpleNamespace(joint_state=client.motion(node).joint_state, **moves)


def _primitives():
    """The motion skills, imported when first used (the only way this module reaches them)."""
    arm = importlib.import_module('aiworker_robot.skills.arm')
    grip = importlib.import_module('aiworker_robot.skills.grip')
    client = importlib.import_module('aiworker_robot.skills._motion_client')
    lift = importlib.import_module('aiworker_robot.skills.lift')
    return SimpleNamespace(arm_pose=arm.arm_pose, movej=arm.movej, movel=arm.movel, grip=grip.grip,
                           lift=lift.lift, joint_state=client.motion().joint_state)


class _Failed(Exception):
    """Ends a skill with its message and its robot_agent failure code ('' = software)."""

    def __init__(self, message, code=''):
        super().__init__(message)
        self.code = code


class _Missed(_Failed):
    """The hand came up empty or never closed; it is open and back at rest, so another attempt may follow."""


def _need(result, what):
    """Pass on a successful primitive result, else end the skill saying which step failed."""
    if not result.get('isdone'):
        raise _Failed('%s failed: %s' % (what, result.get('msg', 'no reason given')), result.get('code', ''))
    return result


def _result(what, steps):
    """Run `steps` and turn every way out into the skill result shape."""
    try:
        return steps()
    except (_Failed, ValueError) as exc:  # a failed step or a bad argument
        return fail(getattr(exc, 'code', ''), '%s: %s' % (what, exc))
    except MotionError as exc:  # the joints could not be read; the message keeps the client's name for it
        return fail('hw_fault', '%s failed: MotionError: %s' % (what, exc))
    except Exception as exc:  # anything else: report it with its type, never raise
        return fail('software', '%s failed: %s: %s' % (what, type(exc).__name__, exc))


def _check_arm(arm, allowed):
    """The arm name in lower case, or ValueError."""
    name = str(arm).strip().lower()  # command-line values may carry blanks or capitals
    if name not in allowed:
        raise ValueError('arm=%s is not one of %s' % (arm, ', '.join(allowed)))
    return name


def _joints(robot):
    """{joint: position} of the whole robot."""
    state = robot.joint_state()
    return state.get('joints', state)  # the HTTP route wraps the map in "joints"


def _reading(robot, arm, data):
    """The gripper joint position of one arm."""
    return float(_joints(robot)[data['gripper_joint'][arm]])


def _prepare(robot, state, side, data):
    """Bring the robot to where pick works from; returns the pose name a refused pick goes back to.

    A robot without a lift just moves the picking arm to `ready`. One with a lift goes to the stance."""
    stance = data['stance']
    if stance['lift_joint'] not in state:
        _need(robot.movej(None, arm=side, inputs='ready'), 'move to ready')
        return 'ready'
    full = [arm for arm in _grasp.ARMS if _grasp.holds(state, arm, data)]
    for step, target in _stance.plan(state, _robot_data.pose(stance['pose']), stance, full):
        if step == 'lift':
            _need(robot.lift(None, inputs=target), 'lift to %g m' % target)
        else:
            _need(robot.movej(None, arm=target, inputs=stance['pose']), 'move to %s' % stance['pose'])
    return stance['pose']


def _holding(robot, arm, data):
    """Is something between the fingers of this arm right now?"""
    return _grasp.holds(_joints(robot), arm, data)


def _move(robot, arm, position, angles):
    """Straight line of the tool point to `position` with the orientation `angles`."""
    values = [round(float(v), 4) for v in position] + list(angles)  # 0.1 mm is enough
    pose = dict(zip(('x', 'y', 'z', 'rx', 'ry', 'rz'), values))
    return robot.movel(None, arm=arm, **pose)


def _raised(position, height):
    """The same point `height` metres higher."""
    return [position[0], position[1], position[2] + height]


def _locate(name, lines=None):
    """find one object; returns its record or ends the skill with find's message. `lines` collects the detector card
    line of a look by camera."""
    found = find(inputs=name)
    if lines is not None and 'detector' in found:
        lines.append(found['detector'])
    _need(found, 'find')
    name, record = next(iter(found['ins'].items()))  # one name asked, one record
    return dict(record, name=name)


@skill
def grasp_succeed(node=None, arm='auto', **params):
    """isdone True when a close of the gripper of `arm` stopped short on something.

    arm='auto' asks both hands (robot_agent's sensor verify gives no parameters): True when either holds."""
    def steps():
        wanted = _check_arm(arm, _grasp.ARMS + ('auto',))
        data = _grasp.facts()
        robot = _robot(node)
        sides = _grasp.ARMS if wanted == 'auto' else (wanted,)
        state = _joints(robot)  # one reading for both hands
        full = [side for side in sides if _grasp.holds(state, side, data)]
        side = full[0] if full else sides[0]
        holding, reading = bool(full), float(state[data['gripper_joint'][side]])
        msg = 'the %s gripper %s (joint %.3f rad)' % (side, 'holds something' if holding else 'is empty', reading)
        # the code only stays on a failure: an empty hand
        return {'isdone': holding, 'code': 'grasp_failed', 'msg': msg, 'arm': side, 'gripper_rad': reading}
    return _result('grasp_succeed', steps)


def _end_unless_may_move_on(arm, moved, failure, where):
    """After a failed move on the way down: end the skill here, commanding nothing more, unless its code allows it."""
    code = moved.get('code', '')
    if code not in MAY_MOVE_ON_CODES:  # after a failed move on the way down
        raise _Failed('%s; no further motion commanded, the %s arm was left where it stopped, %s'
                      % (failure, arm, where), code)


def _at(position):
    """A point as text, mm precision."""
    return '(%s)' % ', '.join('%.3f' % value for value in position)


def _back_above(robot, arm, above, angles, way_down):
    """Up again after a failed way down; when that fails too, end the skill with the arm left where it is."""
    back = _move(robot, arm, above, angles)
    if not back['isdone']:  # no joint move from down there: it could sweep through the table
        raise _Failed('the way down failed (%s) and the %s arm could not get back above the object: %s'
                      % (way_down.get('msg'), arm, back.get('msg')), back.get('code', ''))


def _approach(robot, arm, grasp_point, approach, pitches, data, rest):
    """Move above and then down to the object with the first tilt that works; returns (pitch, tool point)."""
    reason, code = 'no pitch to try', ''
    for pitch in pitches:
        angles = _grasp.tool_down(pitch, data['tool_down_deg'])
        tool_point = _grasp.tool_point(grasp_point, angles, data)  # the pads' middle, not the tool point
        above = _raised(tool_point, approach)
        moved = _move(robot, arm, above, angles)
        if not moved['isdone']:
            _end_unless_may_move_on(arm, moved, 'the move above the object failed: %s' % moved.get('msg'),
                                    'on the way to %s' % _at(above))
        else:
            moved = _move(robot, arm, tool_point, angles)  # straight down
            if not moved['isdone']:
                _end_unless_may_move_on(arm, moved, 'the way down failed: %s' % moved.get('msg'),
                                        'between %s and %s' % (_at(above), _at(tool_point)))
                _back_above(robot, arm, above, angles, moved)  # the next tilt must start from above
        if moved['isdone']:
            return pitch, tool_point
        reason, code = moved.get('msg', 'no reason given'), moved.get('code', '')  # the last refusal, for the report
    robot.movej(None, arm=arm, inputs=rest)  # leave the arm in a known pose; the failure below stands anyway
    tried = ', '.join('%g' % p for p in pitches)
    raise _Failed('cannot reach the object with the %s arm (pitches tried: %s deg): %s' % (arm, tried, reason), code)


def _closed(robot, arm, data):
    """Close the hand, again while the service says the fingers are still moving; False when they never settle."""
    for _ in range(data['close_tries']):
        closed = robot.grip(None, arm=arm, inputs='close')
        if closed['isdone'] or _holding(robot, arm, data):  # a close that stalls ON the object is a grasp
            return True
        if closed.get('code') != 'blocked':  # not "still on the way": a real failure, squeeze no more
            _need(closed, 'grip close')
    return False


def _missed(robot, arm, rest, message):
    """With the empty hand already open and clear, go to the rest pose and report the miss (pick may try again)."""
    moved = robot.movej(None, arm=arm, inputs=rest)
    if not moved.get('isdone'):  # stopped, cancelled or stuck: no further attempt from an unknown pose
        raise _Failed('%s; then the move to %s failed: %s' % (message, rest, moved.get('msg')), moved.get('code', ''))
    raise _Missed(message, 'grasp_failed')


def _close_and_lift(robot, arm, body, tool_point, pitch, approach, lift_height, data, rest, held=None):
    """Close on the object, lift it, and confirm it is still there. `held` = what place is told this hand holds
    (default: `body`, the grasp-data key; an object measured by find has none, so its measured facts)."""
    if not _closed(robot, arm, data):
        message = 'could not grasp %s: the fingers were still moving after %d closes' % (body, data['close_tries'])
        robot.grip(None, arm=arm, inputs='open')
        moved = _move(robot, arm, _raised(tool_point, approach), _grasp.tool_down(pitch, data['tool_down_deg']))
        if not moved['isdone']:  # no joint move from down there: it could sweep through the table
            raise _Failed('%s, and the %s arm could not get back above it: %s' % (message, arm, moved.get('msg')),
                          moved.get('code') or 'grasp_failed')  # an e-stop or a cancel stays one
        _missed(robot, arm, rest, message)
    _held[arm] = body if held is None else held  # remembered before the lift: a failed lift may leave it in the hand
    lifted = _move(robot, arm, _raised(tool_point, lift_height), _grasp.tool_down(pitch, data['tool_down_deg']))
    if not lifted['isdone']:
        state = 'holding' if _holding(robot, arm, data) else 'not holding'
        raise _Failed('lift failed (the %s gripper is %s %s): %s' % (arm, state, body, lifted.get('msg')),
                      lifted.get('code', ''))
    time.sleep(data['hold_check_s'])  # a heavy object may still be sliding out: judge it afterwards
    state = _joints(robot)
    reading = float(state[data['gripper_joint'][arm]])
    if _grasp.holds(state, arm, data):
        return reading
    _held.pop(arm, None)  # the hand is empty after all
    robot.grip(None, arm=arm, inputs='open')  # tidy up after a miss; the failure below stands anyway
    _missed(robot, arm, rest, 'could not grasp %s: the gripper is empty after the lift (joint %.3f rad)'
            % (body, reading))


def _pick(node, inputs, arm, approach, lift_height, pitch, trials, lines):
    """Up to `trials` attempts, each with a new look; only a missed grasp is tried again."""
    data = _grasp.facts()
    arm = _check_arm(arm, _grasp.ARMS + ('auto',))
    approach = _grasp.number('approach', approach, 0.0, 0.5)
    lift_height = _grasp.number('lift_height', lift_height, 0.0, 0.5)
    pitches = _grasp.pitch_list(pitch, data['pitch_deg_candidates'])
    trials = int(_grasp.number('trials', data['pick_trials'] if trials is None else trials, 1, 5))
    name = str(inputs or '').strip()
    if not name or ',' in name:
        raise ValueError('inputs must name one object, got %r' % inputs)
    miss = None
    for _ in range(trials):
        try:
            found = _locate(name, lines)
        except _Failed as gone:
            if miss is None:
                raise
            # the miss is the news, unless the look was stopped by an e-stop or a cancel
            code = gone.code if gone.code in STOP_CODES else miss.code
            raise _Failed('%s; the new look: %s' % (miss, gone), code) from gone
        try:
            return _attempt(node, found, arm, approach, lift_height, pitches, data)
        except _Missed as err:
            miss = err
    raise miss


def _facts_of(found, data):
    """(name to say, facts) of a found object: the declared facts of its grasp-data key, else what find measured.

    A name find could not match to a declared object (a free-text name) comes with `facts` measured from the depth
    (find.py); the grasp then uses them the way it uses declared ones."""
    if found['body'] is not None:
        return found['body'], data['objects'].get(found['body'])
    return found['name'], found.get('facts')


def _attempt(node, found, arm, approach, lift_height, pitches, data):
    """One grasp of the object `found`; every refusal that needs no motion comes first."""
    body, obj = _facts_of(found, data)
    if obj is None:  # size unknown: do not guess a grasp
        raise _Failed('no grasp data for %s in configs/grasp.json' % body)
    if obj.get('measured') and obj['top_m'] + obj['bottom_m'] < data['measured_min_height_m']:  # fingers on the table
        raise _Failed('could not grasp %s: it stands %.3f m high, the fingers need %.3f m (measured, not declared)'
                      % (body, obj['top_m'] + obj['bottom_m'], data['measured_min_height_m']), 'grasp_failed')
    if obj['width_m'] >= data['gripper_max_width_m']:
        raise _Failed('could not grasp %s: %.3f m is wider than the gripper (%.4f m)'
                      % (body, obj['width_m'], data['gripper_max_width_m']), 'grasp_failed')
    side = _grasp.side_of(found['loc_3d']) if arm == 'auto' else arm
    robot = _robot(node)
    state = _joints(robot)
    if _grasp.holds(state, side, data):  # opening it would drop what it has
        raise _Failed('the %s arm is occupied: its gripper already holds something' % side, 'blocked')
    rest = _prepare(robot, state, side, data)
    _need(robot.grip(None, arm=side, inputs='open'), 'grip open')
    grasp_point = _raised(found['loc_3d'], _grasp.grasp_offset(obj, data['finger_depth_m']))
    used, tool_point = _approach(robot, side, grasp_point, approach, pitches, data, rest)
    held = dict(obj, name=body) if obj.get('measured') else None  # place sizes the release from what was measured
    reading = _close_and_lift(robot, side, body, tool_point, used, approach, lift_height, data, rest, held)
    return {'isdone': True, 'msg': 'picked %s with the %s arm' % (body, side), 'arm': side, 'object': body,
            'pitch_deg': used, 'gripper_rad': reading}


@card_model('detector')
@skill
def pick(node=None, inputs=None, arm='auto', approach=0.10, lift_height=0.10, pitch='auto', trials=None):
    """Pick one object: find, ready (a robot with a lift: its stance), open, above, down, close, lift, check.

    pitch='auto' tries top-down first and then forward tilts; a number forces that tilt (0..90 degrees).
    trials = grasp attempts, each with a new find (default: configs/grasp.json pick_trials).
    After looks by camera the result has `detector`, the card line that served (a reserve is said in `msg`).
    """
    lines = []
    result = _result('pick', lambda: _pick(node, inputs, arm, approach, lift_height, pitch, trials, lines))
    return _vision.with_detector(result, _vision.reported_line(lines)) if lines else result


def _holding_arm(robot, arm, obj_body, data):
    """The arm to place with: the one that holds (the named object breaks a tie)."""
    wanted = _grasp.ARMS if arm == 'auto' else (arm,)
    full = [side for side in wanted if _holding(robot, side, data)]
    if not full:
        raise _Failed('nothing in the gripper of the %s arm' % ' or '.join(wanted), 'grasp_failed')
    if len(full) == 1:
        return full[0]
    matching = [side for side in full if obj_body and _held.get(side) == obj_body]
    if len(matching) == 1:  # pick remembers which hand took the named object
        return matching[0]
    raise _Failed('both arms hold something: say which one with arm=left or arm=right')


def _measured_hang(tool_z, body, data):
    """How far the held object's origin really hangs below the tool point, or None when that cannot be trusted.

    The fingers of a low object press on the table while closing and push the hand up, so the grasp is not always
    where pick aimed. A reading far from the aimed grasp means find does not see the held object: ignore it."""
    sizes = data['objects'].get(body) if isinstance(body, str) else None  # a measured object is not in the table
    # unknown body: nothing to compare a reading with; a camera does not see what the hand covers
    found = find(inputs=body) if sizes and body_of_held(body) is None else None
    if not (found and found['isdone']):
        return None
    hang = tool_z - next(iter(found['ins'].values()))['loc_3d'][2]
    aimed = _grasp.grasp_offset(sizes, data['finger_depth_m'])
    return hang if abs(hang - aimed) <= data['hang_max_error_m'] else None


def _release_point(target, obj_body, held_body, hang, data):
    """Where the held object's grasp point goes to let go, and the target position reported back."""
    bottom, offset = _grasp.held_size(held_body, data)
    offset = offset if hang is None else hang  # what is seen beats what pick aimed for
    clearance = data['clearance_m']
    spot = _places.find(target) if isinstance(target, str) else None  # a place the site declares (ENV)
    if spot is not None:  # stand the held object on the place: its centre is its half height above the surface
        target = _places.centre_on(spot, bottom)
    if isinstance(target, list):  # x,y,z = where the centre of the held object should end up
        return _raised(target, offset + clearance), target
    found = _locate(target)
    label, under = _facts_of(found, data)  # declared, or measured by find for a free-text name
    if under is None:
        raise _Failed('no grasp data for the target %s in configs/grasp.json' % label)
    if found['body'] is not None and found['body'] in (obj_body, held_body):
        raise _Failed('the target %s is the object being placed' % found['body'])
    # on top of the target: its top, plus what hangs below the grasp point
    return _raised(found['loc_3d'], under['top_m'] + bottom + offset + clearance), found['loc_3d']


def _lower_and_release(robot, arm, release, angles, approach, data):
    """Above, down, check, open, up, check."""
    above = _raised(release, approach)
    moved = _move(robot, arm, above, angles)
    if not moved['isdone']:
        failure = 'cannot reach above the target, still holding the object: %s' % moved.get('msg')
        _end_unless_may_move_on(arm, moved, failure, 'on the way to %s' % _at(above))
        raise _Failed(failure, moved.get('code', ''))
    moved = _move(robot, arm, release, angles)
    if not moved['isdone']:
        failure = 'way down failed, still holding the object: %s' % moved.get('msg')
        _end_unless_may_move_on(arm, moved, failure, 'between %s and %s' % (_at(above), _at(release)))
        back = _move(robot, arm, above, angles)  # back to the height we came from
        if not back['isdone']:  # an e-stop or a fault on the way back is the news
            raise _Failed('%s; and the %s arm could not get back above the target: %s'
                          % (failure, arm, back.get('msg')), back.get('code', ''))
        raise _Failed(failure, moved.get('code', ''))
    if not _holding(robot, arm, data):  # it slipped out during the transport
        raise _Failed('lost the object on the way: the %s gripper is empty above the target' % arm, 'dropped')
    _need(robot.grip(None, arm=arm, inputs='open'), 'grip open')
    moved = _move(robot, arm, above, angles)
    if not moved['isdone']:
        raise _Failed('released, but the way up failed: %s' % moved.get('msg'), moved.get('code', ''))
    # here the question is whether the fingers opened, whatever they were told: judge by the angle
    if _grasp.between_ends(_reading(robot, arm, data), data):
        raise _Failed('the object is still in the gripper of the %s arm' % arm, 'grasp_failed')


def _need_detector():
    """End a skill when the robot has no `detector` card, also where it would not have to look."""
    try:
        _vision.declared_detector()
    except _vision.NotConfigured as err:
        raise _Failed('find: %s' % err, err.code) from err
    except _vision.VisionError:
        pass  # another card trouble: find reports it where a look is needed


def _place(node, inputs, arm, approach):
    """The place sequence; the target is resolved before anything moves."""
    data = _grasp.facts()
    arm = _check_arm(arm, _grasp.ARMS + ('auto',))
    approach = _grasp.number('approach', approach, 0.0, 0.5)
    obj, target = _grasp.parse_place_inputs(inputs)
    _need_detector()  # before anything moves
    # a free-text name of a running robot: the hand covers the object, pick remembered what it measured (_held)
    covered = bool(obj) and body_of_held(obj) is None and held_by_text(obj)
    obj_body = None if covered or not obj else (body_of_held(obj) or _locate(obj)['body'])
    robot = _robot(node)
    side = _holding_arm(robot, arm, obj_body, data)
    held_body = obj_body or _held.get(side)  # None = unknown, sized from the safe side
    pose = _need(robot.arm_pose(None, arm=side), 'read the tool pose')['pose']
    pad_height = pose[2] + _grasp.grip_rise(pose[3:6], data)  # the pads' middle, which pick aimed at the object (not the tool point)
    release, wanted = _release_point(target, obj_body, held_body, _measured_hang(pad_height, held_body, data), data)
    angles = list(pose[3:6])  # keep the orientation the object was grasped with, so that it stays upright
    tool_point = _grasp.tool_point(release, angles, data)
    _lower_and_release(robot, side, tool_point, angles, approach, data)
    _held.pop(side, None)
    return {'isdone': True, 'msg': 'placed with the %s arm' % side, 'arm': side, 'target': list(wanted)}


@card_model('detector')
@skill
def place(node=None, inputs=None, arm='auto', approach=0.10):
    """Put the held object down: inputs = 'target' or 'object>>target'; target = an object name, a place of ENV or 'x,y,z'.

    'x,y,z' is where the centre of the held object should end up; an object name means on top of it; a place of ENV
    (configs/tasks.py: green mat, left bench spot ...) means standing on that surface. 'object>>' only
    says what is being held (it sets the release height); place does not pick it up first.
    """
    return _result('place', lambda: _place(node, inputs, arm, approach))
