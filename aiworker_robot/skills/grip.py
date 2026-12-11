"""Gripper skill: opening in millimetres; the robot service maps it to the finger joint (the mapping is assumed).

A close that stops short of its target after moving is done with `blocked: true` (usually an object between the
fingers, judged by the service); the caller checks what it holds. A width the gripper does not have is rejected.
"""
from . import _robot_data, _stepper
from ._common import SkillError, arm_name, joint_positions, move_result, number, skill, speed_scale
from ._motion_client import FINGER_JOINTS, MotionClient


@skill
def grip(node=None, arm='left', inputs=None, speed=1.0):
    """inputs = 'open', 'close' or an opening in mm."""
    name = arm_name(arm)
    target_mm = _wanted_mm(inputs)
    scale = speed_scale(speed)
    client = MotionClient()
    reply = _stepper.go_gripper(client, name, target_mm / 1000.0, scale)  # in finger steps if the opening is far
    if name in reply['final']:
        after_mm = reply['final'][name] * 1000.0
    else:  # a refusal reports no gripper: ask where it is
        try:
            after_mm = _opening_mm(joint_positions(client, [FINGER_JOINTS[name]])[FINGER_JOINTS[name]])
        except SkillError:  # a gripper the service does not drive has no reading: say the service's reason, not this one
            if reply['success'] is not True:
                # the reply's own reason, with no opening to report
                return move_result(reply, 'grip %s' % name, opening_mm=None, blocked=False)
            raise
    result = move_result(reply, 'grip %s' % name, opening_mm=round(after_mm, 1),
                         blocked=reply['success'] and reply['blocked'])
    if result['blocked']:
        result['msg'] = 'grip %s stopped at %.1f mm while closing (something in the way)' % (name, after_mm)
    elif result['isdone']:
        result['msg'] = 'grip %s at %.1f mm' % (name, after_mm)
    return result


def _wanted_mm(inputs):
    """The opening in mm of 'open', 'close' or a number."""
    if inputs is None:
        raise SkillError('inputs is required: open, close or an opening in mm')
    closed_mm, open_mm = _robot_data.fact('grippers.opening_mm')  # the widths the gripper has
    # more names (mm) from GRIP_CONFIGS.positions_mm; open and close always stay the profile's own widths
    more = {str(name).strip().lower(): number(value, 'GRIP_CONFIGS positions_mm.%s' % name)
            for name, value in _robot_data.configured('GRIP_CONFIGS', 'positions_mm').items()}
    words = dict(more, **{'open': open_mm, 'close': closed_mm})
    word = str(inputs).strip().lower()
    return words[word] if word in words else number(inputs, 'inputs (open, close or mm)')


@skill
def grip_state(node=None):
    """The opening of both grippers in mm now. Read only: nothing moves."""
    state = joint_positions(MotionClient(), [FINGER_JOINTS['left'], FINGER_JOINTS['right']])
    openings = {side: round(_opening_mm(state[FINGER_JOINTS[side]]), 1) for side in ('left', 'right')}
    return {'isdone': True, 'msg': 'grippers: left %.1f mm, right %.1f mm' % (openings['left'], openings['right']), 'opening_mm': openings}


def _opening_mm(finger_rad):
    """The opening in mm of a finger joint reading."""
    closed_mm, open_mm = _robot_data.fact('grippers.opening_mm')
    at_open = _robot_data.fact('grippers.joint_at_open_rad')
    at_closed = _robot_data.fact('grippers.joint_at_closed_rad')
    return closed_mm + (open_mm - closed_mm) * (finger_rad - at_closed) / (at_open - at_closed)
