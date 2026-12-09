"""Arm skills: read the joints and the tool pose, move in joint space (movej) or in a straight line.

Degrees and metres. movel works in the base frame, movet in the tool frame (no axis swap). Limits are the robot
service's: a target past one is rejected there (code `unreachable`), never clipped. A far target is reached in several
steps (_stepper.py): the service clips each request, the skill asks again until it is there, a step is refused, or the
time budget ends (`in progress`, with the reached share).
"""
import math

from . import _robot_data, _stepper
from ._common import (ARM_SIDES, SkillError, arm_name, joint_positions, move_result, number, numbers,
                      skill, speed_scale)
from ._motion_client import MotionClient
from ._rotation import euler_deg_from_quat, quat_from_euler_deg, quat_mul, rotate

JOINT_COUNT = 7
ABSOLUTE_KEYS = ['r%d' % i for i in range(JOINT_COUNT)]  # r0 = joint1 ... r6 = joint7
OFFSET_KEYS = ['d' + key for key in ABSOLUTE_KEYS]
POSITIONS, ANGLES = ('x', 'y', 'z'), ('rx', 'ry', 'rz')
MOVEL_KEYS = list(POSITIONS + ANGLES) + ['d' + key for key in POSITIONS + ANGLES]
MOVET_KEYS = ['dx', 'dy', 'dz', 'rx', 'ry', 'rz']
# profile -> sign of the tool z in movet: the SG2 tool link's z points back to the wrist (the fingers are at -z, URDF
# end_effector_*_joint at 0,0,-0.215), so -1 makes +dz go out along the fingers; a robot not listed keeps its URDF frame
TOOL_Z_SIGN = {'ffw_sg2': -1.0}


def joint_names(arm):
    side = ARM_SIDES[arm_name(arm)]
    return ['arm_%s_joint%d' % (side, i) for i in range(1, JOINT_COUNT + 1)]


@skill
def arm_joints(node=None, arm='left'):
    """The 7 joint angles of one arm, degrees."""
    # joint state is rad on the wire, the skill answers in degrees
    names = joint_names(arm)
    state = joint_positions(MotionClient(), names)
    joints = [round(math.degrees(state[name]), 2) for name in names]
    return {'isdone': True, 'msg': '%s arm joints %s' % (arm, joints), 'joints': joints}


@skill
def arm_pose(node=None, arm='left'):
    """The tool pose of one arm in the base frame: [x, y, z (m), rx, ry, rz (deg)]."""
    # position in m, orientation as a quaternion
    reply = MotionClient().tool_pose(arm_name(arm))
    pose = [round(v, 4) for v in reply['position']]
    pose += [round(v, 2) for v in euler_deg_from_quat(reply['quaternion'])]
    return {'isdone': True, 'msg': '%s tool pose %s' % (arm, pose), 'pose': pose}


@skill(extra_keys=ABSOLUTE_KEYS + OFFSET_KEYS)
def movej(node=None, arm='left', inputs=None, speed=1.0, **joints):
    """Joint move: inputs = pose name or 7 angles; r0..r6 absolute, dr0..dr6 added on top."""
    names = joint_names(arm)
    # every argument is checked before anything is sent
    offsets = numbers(joints, ABSOLUTE_KEYS + OFFSET_KEYS)
    scale = speed_scale(speed)
    client = MotionClient()
    targets = _joint_targets(client, names, inputs, offsets)
    # blocks until the robot is done: a far target is reached in several clipped steps
    reply = _stepper.go_joints(client, targets, scale)
    final = {name: round(math.degrees(value), 2) for name, value in reply['final'].items()}
    return move_result(reply, 'movej %s' % arm, final_deg=final)


def _joint_targets(client, names, inputs, offsets):
    """{joint: rad} of the joints this request moves."""
    absolute = {int(key[1:]): math.radians(offsets[key]) for key in ABSOLUTE_KEYS if key in offsets}
    added = {int(key[2:]): math.radians(offsets[key]) for key in OFFSET_KEYS if key in offsets}
    # a whole pose given: it replaces every absolute angle
    if inputs is not None:
        if absolute:
            raise SkillError('give either inputs or r0..r6, not both')
        absolute = dict(enumerate(_pose_angles(inputs, names)))  # all 7 joints move
    # an empty request is a mistake, not a move of nothing
    if not absolute and not added:
        raise SkillError('nothing to move: give inputs, r0..r6 or dr0..dr6')
    # joints that only get an offset start from where they are
    relative_only = [names[i] for i in added if i not in absolute]
    current = joint_positions(client, relative_only) if relative_only else {}
    return {names[i]: absolute.get(i, current.get(names[i])) + added.get(i, 0.0)
            for i in sorted(set(absolute) | set(added))}


def _pose_angles(inputs, names):
    """7 angles in rad from a pose name, a list of 7 degrees or that list as text."""
    # a list, or its text, or a pose name
    parts = inputs
    if isinstance(inputs, str):
        parts = [part.strip() for part in inputs.strip().strip('[]()').split(',') if part.strip()]
        if len(parts) == 1 and parts[0][:1].isalpha():
            pose = _robot_data.pose(parts[0])
            return [pose[name] for name in names]
    if not isinstance(parts, (list, tuple)) or len(parts) != len(names):
        raise SkillError('inputs must be a pose name or %d angles, got %r' % (len(names), inputs))
    return [math.radians(number(part, 'inputs')) for part in parts]


@skill(extra_keys=MOVEL_KEYS)
def movel(node=None, arm='left', speed=1.0, **axes):
    """Straight-line tool move in the base frame.

    x, y, z, rx, ry, rz are absolute (an axis not given keeps its value), d* are added on top.
    Without absolute angles, drx, dry, drz turn the tool about the base axes.
    """
    # refuses unknown axes before asking the robot anything
    values = _wanted(axes, MOVEL_KEYS)
    client = MotionClient()
    current = client.tool_pose(arm_name(arm))
    # absolute value (else the present one) plus the offset
    position = [values.get(axis, current['position'][i]) + values.get('d' + axis, 0.0)
                for i, axis in enumerate(POSITIONS)]
    quaternion = _base_orientation(current['quaternion'], values)
    return _move_tool(client, 'movel', arm, position, quaternion, speed_scale(speed), current)


@skill(extra_keys=MOVET_KEYS)
def movet(node=None, arm='left', speed=1.0, **axes):
    """Straight-line move along the tool's own axes: dx, dy, dz (m), then rx, ry, rz (deg) about them.

    On the SG2 +dz goes OUT along the fingers (the URDF z of the tool link points back to the wrist, so dz and rz are
    mirrored here; see TOOL_Z_SIGN)."""
    # only offsets and turns make sense in the tool frame
    values = _tool_z_out(_wanted(axes, MOVET_KEYS))
    client = MotionClient()
    current = client.tool_pose(arm_name(arm))
    # the tool-frame step expressed in the base frame
    offset = rotate(current['quaternion'], [values.get(key, 0.0) for key in ('dx', 'dy', 'dz')])
    position = [start + step for start, step in zip(current['position'], offset)]
    turn = quat_from_euler_deg(*[values.get(key, 0.0) for key in ANGLES])
    quaternion = quat_mul(current['quaternion'], turn)  # on the right = about the tool axes
    return _move_tool(client, 'movet', arm, position, quaternion, speed_scale(speed), current)


def _tool_z_out(values):
    """The movet values with dz and rz mirrored for a robot whose URDF tool z points back to the wrist (see TOOL_Z_SIGN)."""
    sign = TOOL_Z_SIGN.get(_robot_data.profile_name(), 1.0)  # 1.0 = the URDF's own tool frame
    if sign == 1.0:
        return values
    return {key: (sign * value if key in ('dz', 'rz') else value) for key, value in values.items()}


def _wanted(axes, allowed):
    values = numbers(axes, allowed)
    if not values:
        raise SkillError('nothing to move: give one of %s' % ', '.join(allowed))
    return values


def _base_orientation(current, values):
    """The target quaternion of movel."""
    # absolute angles: edit the present ones
    if any(angle in values for angle in ANGLES):
        now = euler_deg_from_quat(current)
        return quat_from_euler_deg(*[values.get(angle, now[i]) + values.get('d' + angle, 0.0)
                                     for i, angle in enumerate(ANGLES)])
    # relative angles only
    turns = [values.get('d' + angle, 0.0) for angle in ANGLES]
    if any(turns):
        return quat_mul(quat_from_euler_deg(*turns), current)  # on the left = about the base axes
    return current  # untouched: no round trip through angles


def _move_tool(client, what, arm, position, quaternion, scale, start):
    # several requests if the line is long; `start` (the pose read above) is the way's beginning, no extra read
    reply = _stepper.go_cartesian(client, arm_name(arm), position, quaternion, scale, start=start)
    return move_result(reply, '%s %s' % (what, arm))
