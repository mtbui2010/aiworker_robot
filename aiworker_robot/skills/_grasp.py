"""Grasp decisions as plain functions over the declared facts in configs/grasp.json (no motion here).

The tool point is the point between the fingers; tool +z points out of the gripper. Top-down is rx=180, ry=0; a pitch
tilts the gripper forward (ry=-pitch) about the base y axis, so the fingers still close along y.
"""
import json
import math
from pathlib import Path

DATA_FILE = Path(__file__).resolve().parents[1] / 'configs' / 'grasp.json'
ARMS = ('left', 'right')


def facts():
    """The declared grasp facts as {name: value}, plus 'objects' as {body: sizes}.

    configs/grasp.json holds the defaults; what the selected robot profile states under hardware_facts.grasp replaces them
    (a whole fact, or one key of one object), so a robot with another gripper or tool frame needs no code."""
    raw = json.loads(DATA_FILE.read_text())
    out = {name: fact['value'] for name, fact in raw.items() if name not in ('about', 'objects')}
    out['objects'] = {body: dict(sizes) for body, sizes in raw['objects'].items()}
    own = _own_facts()
    for body, sizes in own.pop('objects', {}).items():  # one key of one object, e.g. its grasp_depth_m
        out['objects'].setdefault(body, {}).update(sizes)
    out.update(own)
    return out


def _own_facts():
    """The profile's hardware_facts.grasp as {name: value}; {} when it has none or the profile cannot be read here."""
    try:
        from . import _robot_data  # noqa: PLC0415  (lazy: this module stays stdlib only until a profile is asked)
        from ._common import SkillError  # noqa: PLC0415
        try:
            return _robot_data.group('grasp')
        except SkillError:  # the profile cannot be read: the other skills say so; the defaults of grasp.json stand here
            return {}
    except ImportError:  # no robot_body in this python (a bare script): the defaults of grasp.json stand
        return {}


def number(name, value, low=0.0, high=math.inf):
    """`value` (may be a string from the command line) as a finite float inside [low, high]."""
    out = float(value)
    if not (math.isfinite(out) and low <= out <= high):
        raise ValueError('%s=%s is outside %s..%s' % (name, value, low, high))
    return out


def side_of(position):
    """The arm on the same side as the object (+y is the robot's left)."""
    return 'left' if position[1] > 0 else 'right'


def grasp_offset(obj, finger_depth):
    """How far above the object's origin the tool point goes, so the fingers do not run into its top.

    An object may declare `grasp_depth_m`, its own depth below the top, in place of the gripper's."""
    return max(0.0, obj['top_m'] - obj.get('grasp_depth_m', finger_depth))


def pitch_list(pitch, candidates):
    """The tool pitches to try: all candidates for 'auto', else the one asked for."""
    if str(pitch).strip().lower() == 'auto':
        return [float(p) for p in candidates]
    return [number('pitch', pitch, 0.0, 90.0)]


def tool_down(pitch, down=(180.0, 0.0, 0.0)):
    """Euler angles (degrees, R = Rz*Ry*Rx) of a gripper pointing down (`down`: the robot's own, grasp.json tool_down_deg),
    tilted forward by `pitch`."""
    return [down[0], down[1] - pitch, down[2]]


def _rotation(angles):
    """The 3x3 matrix (rows) of the Euler angles in degrees, R = Rz*Ry*Rx."""
    rx, ry, rz = (math.radians(a) for a in angles)
    cx, sx, cy, sy, cz, sz = math.cos(rx), math.sin(rx), math.cos(ry), math.sin(ry), math.cos(rz), math.sin(rz)
    return [[cz * cy, cz * sy * sx - sz * cx, cz * sy * cx + sz * sx],
            [sz * cy, sz * sy * sx + cz * cx, sz * sy * cx - cz * sx],
            [-sy, cy * sx, cy * cx]]


def _centre_in_base(angles, centre):
    """The grip centre (tool-frame vector `centre`) turned into the base frame by the tool orientation."""
    return [sum(row[i] * centre[i] for i in range(3)) for row in _rotation(angles)]


def tool_point(point, angles, data):
    """Where the tool point must go so that the middle of the finger pads is at `point`.

    A robot that states the pads' place in its tool frame (grasp facts `grip_centre_in_tool_m`) gets the whole offset
    (the tool point is the pad centre less that vector turned by the tool orientation). Without it the BG2's rule stands:
    only the horizontal shift `pad_offset_m` of over_pads."""
    centre = data.get('grip_centre_in_tool_m')
    if centre is None:
        return over_pads(point, angles, data['pad_offset_m'])
    return [p - shift for p, shift in zip(point, _centre_in_base(angles, centre))]


def grip_rise(angles, data):
    """How far the pad centre is above the tool point with this tool orientation (m); 0 for the BG2's rule."""
    centre = data.get('grip_centre_in_tool_m')
    return 0.0 if centre is None else _centre_in_base(angles, centre)[2]


def over_pads(point, angles, pad_offset):
    """Where the tool point must go so that the finger PADS are horizontally at `point`.

    The pads sit `pad_offset` behind the tool point, so a tilted gripper must reach that much further along its own
    horizontal direction; otherwise it pinches off centre and a heavy object swings. Straight down needs no shift.
    """
    rx, ry, rz = (math.radians(a) for a in angles)
    # horizontal part of the tool z axis: the third column of Rz*Ry*Rx
    axis_x = math.cos(rz) * math.sin(ry) * math.cos(rx) + math.sin(rz) * math.sin(rx)
    axis_y = math.sin(rz) * math.sin(ry) * math.cos(rx) - math.cos(rz) * math.sin(rx)
    return [point[0] + pad_offset * axis_x, point[1] + pad_offset * axis_y, point[2]]


def between_ends(reading, data):
    """True when the fingers are neither open nor closed. On its own this does not mean they hold anything."""
    margin = data['gripper_margin_rad']
    return data['gripper_open_rad'] + margin < reading < data['gripper_closed_rad'] - margin


def holds(state, arm, data):
    """True when something is between the fingers of `arm`: a close command stopped short on it.

    `state` is {joint: position}; its `commands` ({joint: commanded target} of the joints at rest) say what the
    gripper was told. A gripper with no entry is still moving and is not judged. A server that reports no commands
    at all leaves only the angle, which cannot tell a parked half-open hand from a full one."""
    joint = data['gripper_joint'][arm]
    reading = float(state[joint])
    if not between_ends(reading, data):
        return False
    commands = getattr(state, 'commands', None)
    if commands is None:
        return True
    # closing raises the joint value: short of the command = the command is still further closed
    return joint in commands and float(commands[joint]) - reading > data['gripper_margin_rad']


def held_size(body, data):
    """(bottom_m, grasp offset) of the held object; unknown body -> the largest graspable ones (releases higher).

    `body` is a grasp-data key, or the facts themselves (a dict) of an object find measured."""
    objects = data['objects']
    if isinstance(body, dict):  # measured by find: no key, its own facts
        known = [body]
    elif body in objects:
        known = [objects[body]]
    else:
        known = [o for o in objects.values() if o['width_m'] <= data['gripper_max_width_m']]
    return (max(o['bottom_m'] for o in known), max(grasp_offset(o, data['finger_depth_m']) for o in known))


def parse_place_inputs(inputs):
    """'target' or 'obj>>target' -> (obj or None, target name or [x, y, z]); raises ValueError."""
    text = str(inputs or '').strip()
    obj, arrow, target = text.rpartition('>>')
    obj, target = obj.strip() or None, target.strip()
    if not target or (arrow and not obj):
        raise ValueError('inputs must be "target" or "object>>target", got %r' % text)
    if ',' not in target:
        return obj, target
    parts = target.split(',')
    if len(parts) != 3:
        raise ValueError('a point is "x,y,z", got %r' % target)
    return obj, [number('target', p, -math.inf) for p in parts]
