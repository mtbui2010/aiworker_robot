"""Gripper skill: opening in millimetres, mapped linearly to the gripper joint (the mapping is assumed).

A close that stops short of its target after moving is done with `blocked: true` (usually an object
between the fingers); the caller checks what it holds.
"""
from . import _robot_data
from ._common import ARM_SIDES, SkillError, arm_name, joint_positions, move_result, number, skill, speed_scale
from ._motion_client import MotionClient

MOVED_MM = 1.0  # less travel than this means the gripper did not move


@skill
def grip(node=None, arm='left', inputs=None, speed=1.0):
    """inputs = 'open', 'close' or an opening in mm."""
    joint = 'gripper_%s_joint1' % ARM_SIDES[arm_name(arm)]
    # the widths the gripper has, from the profile
    closed_mm, open_mm = _robot_data.fact('grippers.opening_mm')
    target_mm, note = _wanted_mm(inputs, closed_mm, open_mm)
    scale = speed_scale(speed)
    client = MotionClient()
    # needed to tell a stopped close from a dead gripper
    before_mm = _opening_mm(joint_positions(client, [joint])[joint])
    reply = client.move_joints({joint: _joint_value(target_mm)}, scale)
    reached = reply['final'].get(joint)
    if reached is None:  # a refusal may report no joint: ask where it is
        reached = joint_positions(client, [joint])[joint]
    after_mm = _opening_mm(reached)
    return _grip_result(reply, arm, before_mm, target_mm, after_mm, note)


def _wanted_mm(inputs, closed_mm, open_mm):
    """(opening in mm, note) from 'open', 'close' or a number."""
    if inputs is None:
        raise SkillError('inputs is required: open, close or an opening in mm')
    # the two named widths
    words = {'open': open_mm, 'close': closed_mm}
    if str(inputs).strip().lower() in words:
        return words[str(inputs).strip().lower()], ''
    # else a width in mm
    wanted = number(inputs, 'inputs (open, close or mm)')
    clipped = min(max(wanted, closed_mm), open_mm)
    return clipped, '' if clipped == wanted else ' (clipped to %g..%g mm)' % (closed_mm, open_mm)


def _ends():
    """(joint position when open, when closed, widest opening, narrowest opening)."""
    closed_mm, open_mm = _robot_data.fact('grippers.opening_mm')
    return (_robot_data.fact('grippers.joint_at_open_rad'),
            _robot_data.fact('grippers.joint_at_closed_rad'), open_mm, closed_mm)


def _joint_value(opening_mm):
    at_open, at_closed, open_mm, closed_mm = _ends()
    return at_closed + (at_open - at_closed) * (opening_mm - closed_mm) / (open_mm - closed_mm)


def _opening_mm(joint_value):
    at_open, at_closed, open_mm, closed_mm = _ends()
    return closed_mm + (open_mm - closed_mm) * (joint_value - at_closed) / (at_open - at_closed)


def _grip_result(reply, arm, before_mm, target_mm, after_mm, note):
    """The skill result; a stopped close is not a failure."""
    what = 'grip %s' % arm
    result = move_result(reply, what, opening_mm=round(after_mm, 1), blocked=False)
    # it travelled towards closed and is still wider than asked: something is in the way
    stopped_closing = (target_mm < after_mm < before_mm - MOVED_MM
                       and reply['status'] != 'canceled')
    if not result['isdone'] and stopped_closing:
        result.update(isdone=True, blocked=True,
                      msg='%s stopped at %.1f mm while closing (something in the way)' % (what, after_mm))
    elif result['isdone']:
        result['msg'] = '%s at %.1f mm' % (what, after_mm)
    result['msg'] += note
    return result
