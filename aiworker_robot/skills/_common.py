"""Shared pieces of the AI Worker's skills: argument checks and the result of a move.

The never-raise wrapper, the number checks and the result shape are robot_body.skill's.
"""
from robot_body.skill.result import answer, fail
from robot_body.skill.wrapper import SkillError, number, skill, speed_scale

from ._motion_client import JointState

__all__ = ['ARM_SIDES', 'SkillError', 'answer', 'arm_name', 'card_model', 'fail', 'joint_positions', 'move_result', 'number',
           'numbers', 'skill', 'speed_scale']

ARM_SIDES = {'left': 'l', 'right': 'r'}  # arm name -> the letter in its joint names


def card_model(card):
    """robot_agent's `card_model`: the skill takes model='default' or a name the user added to the AI card `card`; a wrong
    one ends it before it moves. Without a robot_agent that has it (bare script, tests) the skill is as it is."""
    try:
        from robot_agent.core.ai_cards import card_model as core  # noqa: PLC0415  (optional here)
    except ImportError:
        return lambda fn: fn
    return core(card)


def numbers(params, allowed):
    """{name: float} of keyword parameters whose names are all in `allowed`."""
    # a typo must not become a smaller move
    unknown = sorted(set(params) - set(allowed))
    if unknown:
        raise SkillError('unknown parameter(s) %s (known: %s)' % (', '.join(unknown), ', '.join(allowed)))
    return {name: number(value, name) for name, value in params.items()}


def arm_name(arm):
    name = str(arm).strip().lower()
    if name not in ARM_SIDES:
        raise SkillError('unknown arm %r (left or right)' % (arm,))
    return name


def joint_positions(client, names):
    """JointState of these joints from the server (their commands stay with it)."""
    state = client.joint_state()
    missing = [name for name in names if name not in state]
    if missing:
        raise SkillError('joint state has no %s' % ', '.join(missing))
    positions = {name: number(state[name], name) for name in names}
    return JointState(positions, getattr(state, 'commands', None))


def move_result(reply, what, **extra):
    """The skill result of a move reply {success, status, message, code, final}; a failure carries the code."""
    done = reply['success'] is True
    if reply.get('partial'):  # under way when the time budget ended: not an error, the skill says how far it got
        msg = '%s %s' % (what, reply['message'])  # 'movej left in progress: 40% of the way ...'
        extra = dict(extra, partial=True)
    elif done:
        msg = '%s done' % what
    else:
        msg = '%s failed (%s): %s' % (what, reply['status'], reply['message'])
    # a move made in several steps says how many and how far it got
    if reply.get('steps', 1) > 1 or reply.get('partial'):  # a move that fitted one step answers as it always did
        extra = dict(extra, steps=reply['steps'], fraction=round(reply['fraction'], 3))
    # a failure the service gave no code for is a fault of the robot
    return answer(done, msg, reply.get('code') or 'hw_fault', status=reply['status'], **extra)
