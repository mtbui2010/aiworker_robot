"""Head skill: pitch ry (positive = down) and yaw rz (positive = left), degrees or names from the profile."""
import math

from . import _robot_data
from ._common import SkillError, move_result, number, skill, speed_scale
from ._motion_client import MotionClient

PITCH_JOINT, YAW_JOINT = 'head_joint1', 'head_joint2'
POSE_NAMES = ('ready', 'home')  # whole poses of the profile that moveh accepts


@skill
def moveh(node=None, inputs=None, ry=None, rz=None, speed=1.0):
    """inputs = names ('down', 'down,left', 'ready'); ry, rz = degrees or a name; a name in inputs wins."""
    # {name: degrees} tables of the profile
    pitch_names = _robot_data.fact('head.pitch_positions_deg')
    yaw_names = _robot_data.fact('head.yaw_positions_deg')
    targets = {}  # {joint: rad} of the axes that were asked for
    for joint, value, names, key in ((PITCH_JOINT, ry, pitch_names, 'ry'), (YAW_JOINT, rz, yaw_names, 'rz')):
        if value is not None:
            targets[joint] = math.radians(_degrees(value, names, key))
    targets.update(_named_targets(inputs, pitch_names, yaw_names))
    if not targets:
        raise SkillError('nothing to move: give inputs, ry or rz')
    return _move_head(targets, speed_scale(speed))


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


def _move_head(targets, scale):
    # every target is brought inside its limits and said
    notes, clipped = '', {}
    for joint, value in targets.items():
        clipped[joint], note = _robot_data.clip(joint, value)
        notes += note
    reply = MotionClient().move_joints(clipped, scale)
    # where the head ended, in degrees
    final = reply['final']
    # head_ry, head_rz: a plan hands results to the next step, where ry, rz would turn a wrist
    angles = {key: round(math.degrees(final[joint]), 2)
              for key, joint in (('head_ry', PITCH_JOINT), ('head_rz', YAW_JOINT)) if joint in final}
    result = move_result(reply, 'moveh', **angles)
    result['msg'] += notes
    return result
