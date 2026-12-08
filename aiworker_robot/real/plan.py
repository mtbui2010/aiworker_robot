"""From a command to trajectories: validate, check the limits, clip the step, time it. Pure: no link, no clock.

`current` is the fresh measured state {joint: position}. A bad request raises Rejection (nothing is sent); a request
that is too big for one step is cut down to the step and the Plan says so in `note`, so that the caller can tell the
skill that the target was NOT reached.
"""
import math
from dataclasses import dataclass, field

from .link import TrajectoryPoint
from .safety import duration_s, speed_limit, step_limit, step_scale

SLACK = 0.002  # rad or m: the rounding past a limit that is accepted (the sim API's slack)
QUATERNION_ERROR = 1e-3  # |q| may differ from 1 by this much
LINE_SEGMENT_S = 0.05  # no waypoint of a line comes sooner than this after the one before


class Rejection(Exception):
    """The request is refused as it stands; `code` is `unreachable` (past a limit) or `software` (bad input)."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


@dataclass
class Plan:
    """What to send and what to expect."""

    goals: dict  # {controller: (joint names, [TrajectoryPoint])}
    expected: dict  # {joint: where it should end}
    duration_s: float
    note: str = ''  # not empty = the target was cut down; says how
    gripper: dict = field(default_factory=dict)  # {'arm', 'finger', 'closing', 'before_width', 'width'} of a gripper move
    start: dict = field(default_factory=dict)  # where the move began ({joint: value}, a gripper: {arm: width}); set by the service
    stops: int = 0  # how many stops the service had seen when it took the command; set by the service


def number(value, name):
    """A finite float from a JSON number (not a bool or text)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise Rejection('software', '%s must be a finite number' % name)
    return float(value)


def speed_scale(params):
    """The speed scale in (0, 1]; 1 when the command gives none."""
    scale = number(params.get('speed_scale', 1.0), 'speed_scale')
    if not 0.0 < scale <= 1.0:
        raise Rejection('software', 'speed_scale must be in (0, 1]')
    return scale


def _inside(profile, name, value):
    """`value` held inside the joint's limits; Rejection `unreachable` when it is past them by more than SLACK."""
    low, high = profile.limits(name)
    if not low - SLACK <= value <= high + SLACK:
        raise Rejection('unreachable', '%s = %.4f is outside [%s, %s]' % (name, value, low, high))
    return min(max(value, low), high)


def _speeds(profile, config, names, scale):
    """{joint: speed this move is timed with}."""
    return {name: speed_limit(config, profile.joints[name].kind, profile.joints[name].max_velocity) * scale
            for name in names}


def plan_joints(profile, config, current, targets, scale):
    """Plan joints/move: arm, head and lift joints (never the finger joints, those are the gripper's)."""
    if not isinstance(targets, dict) or not targets:
        raise Rejection('software', 'targets must be a non-empty object of {joint: number}')
    fingers = set(profile.finger_arms())
    unknown = sorted(str(name) for name in targets if name not in profile.joints or name in fingers
                     or profile.controller_of(name) is None)
    if unknown:
        raise Rejection('software', 'unknown or not commandable joint(s): %s' % ', '.join(unknown))
    wanted = {name: _inside(profile, name, number(value, name)) for name, value in targets.items()}
    deltas = {name: wanted[name] - current[name] for name in wanted}
    steps = {name: step_limit(config, profile.joints[name].kind, profile.joints[name].max_step) for name in wanted}
    factor = step_scale(deltas, steps)
    sent = {name: current[name] + deltas[name] * factor for name in wanted}
    duration = duration_s({name: deltas[name] * factor for name in wanted}, _speeds(profile, config, wanted, scale),
                          config)
    note = _clip_note(wanted, current, sent) if factor < 1.0 else ''
    return Plan(_goals(profile, sent, duration), sent, duration, note)


def _clip_note(wanted, current, sent):
    """The sentence of a move cut down to the step limit."""
    name = max(wanted, key=lambda joint: abs(wanted[joint] - current[joint]))
    return ('step limited: %s was asked to move %.4f and moves %.4f (the limit is per command: repeat the command, '
            'or raise the limit when the service starts)' % (name, wanted[name] - current[name],
                                                             sent[name] - current[name]))


def _goals(profile, positions, duration):
    """One goal per controller: the joints of `positions` that the controller owns, all arriving at `duration`."""
    goals = {}
    for name in positions:
        goals.setdefault(profile.controller_of(name), []).append(name)
    return {controller: (names, [TrajectoryPoint({name: positions[name] for name in names}, duration)])
            for controller, names in goals.items()}


def plan_gripper(profile, config, current, name, width, scale):
    """Plan gripper/move: one finger joint to the angle of an opening in m."""
    if isinstance(name, str) and name in profile.arms and name not in profile.grippers:  # known arm, no angle facts
        raise Rejection('software', 'the gripper of the %s arm is not driven: profile %s does not state which finger '
                        'angle is open and which is closed' % (name, profile.name))
    if not isinstance(name, str) or name not in profile.grippers:
        raise Rejection('software', 'unknown gripper %r' % (name,))
    mapping = profile.grippers[name]
    width = number(width, 'width')
    if not -SLACK <= width <= mapping.max_width + SLACK:
        raise Rejection('unreachable', 'width = %.4f is outside [0, %s]' % (width, mapping.max_width))
    finger = mapping.joint
    target = _inside(profile, finger, mapping.angle_of(min(max(width, 0.0), mapping.max_width)))
    before = current[finger]
    wanted = target - before
    joint = profile.joints[finger]
    factor = step_scale({finger: wanted}, {finger: step_limit(config, joint.kind, joint.max_step)})  # same clip as the arm joints
    target = before + wanted * factor  # where this command sends the finger
    duration = duration_s({finger: wanted * factor}, _speeds(profile, config, [finger], scale), config)
    goals = {profile.controller_of(finger): ([finger], [TrajectoryPoint({finger: target}, duration)])}
    detail = {'arm': name, 'finger': finger, 'before_width': mapping.width_of(before),
              'closing': mapping.width_of(target) < mapping.width_of(before)}
    note = _clip_note({finger: before + wanted}, current, {finger: target}) if factor < 1.0 else ''
    return Plan(goals, {finger: target}, duration, note, gripper=detail)


def plan_line(profile, config, kinematics, current, arm, position, quaternion, scale):
    """Plan joints/move_linear: the waypoints of the kinematic model, cut at the step limit."""
    from robot_body.unified.capabilities.joints import Unreachable  # noqa: PLC0415
    if not isinstance(arm, str) or arm not in profile.arms:
        raise Rejection('software', 'unknown arm %r (known: %s)' % (arm, ', '.join(sorted(profile.arms))))
    position = _vector(position, 3, 'position')
    quaternion = _vector(quaternion, 4, 'quaternion')
    norm = math.sqrt(sum(v * v for v in quaternion))
    if abs(norm - 1.0) > QUATERNION_ERROR:
        raise Rejection('software', 'quaternion must have length 1')
    try:
        path = kinematics.linear_path(arm, dict(current), position, [v / norm for v in quaternion])
    except Unreachable as err:
        raise Rejection('unreachable', str(err)) from err
    if not path:
        raise Rejection('unreachable', 'the kinematics gave an empty path')
    group = set(profile.arms[arm]['joints'])
    checked = []
    for waypoint in path:  # every waypoint is judged before anything moves
        if not set(waypoint) <= group:
            raise Rejection('software', 'a waypoint names joints outside the %s arm' % arm)
        checked.append({name: _inside(profile, name, number(value, name)) for name, value in waypoint.items()})
    return _line_plan(profile, config, current, checked, scale)


def _vector(values, count, name):
    if not isinstance(values, (list, tuple)) or len(values) != count:
        raise Rejection('software', '%s must be a list of %d numbers' % (name, count))
    return [number(value, name) for value in values]


def _line_plan(profile, config, current, path, scale):
    """The trajectory of the waypoints that stay inside the step limit of the start, timed by joint speed."""
    names = sorted({name for waypoint in path for name in waypoint})
    steps = {name: step_limit(config, profile.joints[name].kind, profile.joints[name].max_step) for name in names}
    speeds = _speeds(profile, config, names, scale)
    kept, last = [], {name: current[name] for name in names}
    for waypoint in path:
        point = {name: waypoint.get(name, last[name]) for name in names}
        if any(abs(point[name] - current[name]) > steps[name] for name in names):
            break  # the rest of the line is for the next command
        kept.append(point)
        last = point
    if not kept:
        raise Rejection('software', 'step limited: the first waypoint of the line is already beyond the step limit; '
                        'nothing was sent')
    points, clock, before = [], 0.0, {name: current[name] for name in names}
    for point in kept:
        clock += max(LINE_SEGMENT_S, max(abs(point[name] - before[name]) / speeds[name] for name in names))
        points.append((clock, point))
        before = point
    stretch = max(1.0, config.min_duration_s / clock)  # a short line is not played faster than the minimum
    trajectory = [TrajectoryPoint(point, time * stretch) for time, point in points]
    controller = profile.controller_of(names[0])
    note = '' if len(kept) == len(path) else ('step limited: only %d of %d waypoints of the line are inside the step '
                                              'limit; repeat the command for the rest' % (len(kept), len(path)))
    return Plan({controller: (names, trajectory)}, dict(kept[-1]), trajectory[-1].time_s, note)
