"""Lift skills: the height of the lift joint in metres (profile limits; 0 = top)."""
from . import _robot_data
from ._common import SkillError, joint_positions, move_result, number, skill, speed_scale
from ._motion_client import MotionClient

LIFT_JOINT = 'lift_joint'


@skill
def lift(node=None, inputs=None, speed=1.0):
    """inputs = height in m, 'lowest', 'highest' or 'home'; beyond the range is clipped."""
    if inputs is None:
        raise SkillError('inputs is required: a height in m, lowest, highest or home')
    return _move_lift(MotionClient(), 'lift', _height(inputs), speed)


@skill
def dlift(node=None, inputs=None, speed=1.0):
    """inputs = metres to add to the present height (negative = down)."""
    if inputs is None:
        raise SkillError('inputs is required: metres to move')
    step = number(inputs, 'inputs')
    # relative to the measured height
    client = MotionClient()
    now = joint_positions(client, [LIFT_JOINT])[LIFT_JOINT]
    return _move_lift(client, 'dlift', now + step, speed)


def _height(inputs):
    # the names stand for facts of the lift joint
    low, high = _robot_data.limits(LIFT_JOINT)
    named = {'lowest': low, 'highest': high, 'home': _robot_data.home(LIFT_JOINT)}
    word = str(inputs).strip().lower()
    return named[word] if word in named else number(inputs, 'inputs (m, lowest, highest or home)')


def _move_lift(client, what, height, speed):
    # never command beyond the range
    target, note = _robot_data.clip(LIFT_JOINT, height)
    reply = client.move_joints({LIFT_JOINT: target}, speed_scale(speed))
    final = reply['final'].get(LIFT_JOINT)
    result = move_result(reply, what, position=None if final is None else round(final, 4))
    result['msg'] += note
    return result
