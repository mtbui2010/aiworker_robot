"""Head skill: pitch ry (positive = down) and yaw rz (positive = left), degrees or names from the profile."""
import math

from . import _robot_data, _stepper
from ._common import SkillError, joint_positions, move_result, number, skill, speed_scale
from ._motion_client import motion

PITCH_JOINT, YAW_JOINT = 'head_joint1', 'head_joint2'
POSE_NAMES = ('ready', 'home')  # whole poses of the profile that moveh accepts


@skill
def head_state(node=None):
    """The head's pitch (positive = down) and yaw (positive = left) now, degrees. Read only: nothing moves."""
    state = joint_positions(motion(node), [PITCH_JOINT, YAW_JOINT])
    pitch, yaw = (round(math.degrees(state[joint]), 1) for joint in (PITCH_JOINT, YAW_JOINT))
    return {'isdone': True, 'msg': 'head pitch %.1f deg (down +), yaw %.1f deg (left +)' % (pitch, yaw), 'pitch': pitch, 'yaw': yaw}


@skill
def moveh(node=None, inputs=None, ry=None, rz=None, speed=1.0, dry=None, drz=None):
    """inputs = names ('down', 'down,left', 'ready'); ry, rz = degrees or a name; a name in inputs wins.

    dry, drz = degrees ADDED to where the head is now (a small nudge, like dlift); not with an absolute angle of that axis.
    """
    # {name: degrees} tables of the profile
    # the profile's names, then the names of HEAD_CONFIGS (common/site layers) on top
    pitch_names = dict(_robot_data.fact('head.pitch_positions_deg'), **_robot_data.configured('HEAD_CONFIGS', 'pitch'))
    yaw_names = dict(_robot_data.fact('head.yaw_positions_deg'), **_robot_data.configured('HEAD_CONFIGS', 'yaw'))
    targets = {}  # {joint: rad} of the axes that were asked for
    for joint, value, names, key in ((PITCH_JOINT, ry, pitch_names, 'ry'), (YAW_JOINT, rz, yaw_names, 'rz')):
        if value is not None:
            targets[joint] = math.radians(_degrees(value, names, key))
    targets.update(_named_targets(inputs, pitch_names, yaw_names))
    targets.update(_nudged_targets(node, targets, {PITCH_JOINT: dry, YAW_JOINT: drz}))  # relative angles, from where the head is
    if not targets:
        raise SkillError('nothing to move: give inputs, ry, rz, dry or drz')
    return _move_head(node, targets, speed_scale(speed))


def _nudged_targets(node, absolute, offsets):
    """{joint: rad} of the axes given a relative angle (degrees), counted from the measured angle."""
    keys = {PITCH_JOINT: 'dry', YAW_JOINT: 'drz'}
    asked = {joint: number(value, keys[joint]) for joint, value in offsets.items() if value is not None}
    both = sorted(keys[joint] for joint in asked if joint in absolute)
    if both:  # one axis cannot be told both where to be and by how much to move
        raise SkillError('give either an absolute angle (ry, rz, a name) or a relative one for the axis of %s, not both'
                         % ', '.join(both))
    if not asked:
        return {}
    now = joint_positions(motion(node), list(asked))  # the measured head angles, rad
    return {joint: now[joint] + math.radians(degrees) for joint, degrees in asked.items()}


def _degrees(value, names, key):
    word = str(value).strip().lower()
    # a name of this axis, else a number
    return names[word] if word in names else number(value, '%s (degrees or %s)' % (key, ', '.join(names)))


def _named_targets(inputs, pitch_names, yaw_names):
    """{joint: rad} of a comma separated list of names."""
    targets = {}
    for word in (part.strip().lower() for part in str(inputs or '').split(',') if part.strip()):
        # pitch names first, then yaw names, then whole poses
        if word in pitch_names:
            targets[PITCH_JOINT] = math.radians(pitch_names[word])
        elif word in yaw_names:
            targets[YAW_JOINT] = math.radians(yaw_names[word])
        elif word in POSE_NAMES:
            pose = _robot_data.pose(word)
            targets.update({joint: pose[joint] for joint in (PITCH_JOINT, YAW_JOINT)})
        else:
            known = ', '.join(list(pitch_names) + list(yaw_names) + list(POSE_NAMES))
            raise SkillError('unknown head position %r (known: %s)' % (word, known))
    return targets


def _move_head(node, targets, scale):
    reply = _stepper.go_joints(motion(node), targets, scale)  # past a limit: rejected there, nothing moves
    # where the head ended, in degrees
    final = reply['final']
    # head_ry, head_rz: a plan hands results to the next step, where ry, rz would turn a wrist
    angles = {key: round(math.degrees(final[joint]), 2)
              for key, joint in (('head_ry', PITCH_JOINT), ('head_rz', YAW_JOINT)) if joint in final}
    return move_result(reply, 'moveh', **angles)
