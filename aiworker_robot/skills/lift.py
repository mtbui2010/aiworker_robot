"""Lift skills: the height of the lift joint in metres (0 = top); a height past a limit is rejected by the service."""
from . import _robot_data, _stepper
from ._common import SkillError, joint_positions, move_result, number, skill, speed_scale
from ._motion_client import MotionClient

LIFT_JOINT = 'lift_joint'


@skill
def lift(node=None, inputs=None, speed=1.0):
    """inputs = height in m, 'lowest', 'highest' or 'home'."""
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


@skill
def lift_state(node=None):
    """The present height of the lift in metres (0 = top). Read only: nothing moves."""
    height = joint_positions(MotionClient(), [LIFT_JOINT])[LIFT_JOINT]
    return {'isdone': True, 'msg': 'lift at %.3f m (0 = top)' % height, 'height': round(height, 4)}


def _height(inputs):
    # the names stand for facts of the lift joint
    low, high = _robot_data.limits(LIFT_JOINT)
    named = {'lowest': low, 'highest': high, 'home': _robot_data.home(LIFT_JOINT)}
    # more names (metres) from LIFT_CONFIGS.positions of the common/site layers; the limits still apply in the service
    named.update({str(name).strip().lower(): number(value, 'LIFT_CONFIGS positions.%s' % name)
                  for name, value in _robot_data.configured('LIFT_CONFIGS', 'positions').items()})
    word = str(inputs).strip().lower()
    return named[word] if word in named else number(inputs, 'inputs (m, lowest, highest or home)')


def _move_lift(client, what, height, speed):
    reply = _stepper.go_joints(client, {LIFT_JOINT: height}, speed_scale(speed))  # in 0.02 m steps if it is far
    final = reply['final'].get(LIFT_JOINT)
    return move_result(reply, what, position=None if final is None else round(final, 4))
