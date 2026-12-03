"""Shared pieces of the motion skills: the never-raise wrapper, argument checks and the result of a move."""
import functools
import inspect
import math

from ._motion_client import JointState, MotionError

ARM_SIDES = {'left': 'l', 'right': 'r'}  # arm name -> the letter in its joint names


class SkillError(ValueError):
    """A request the skill will not carry out; the message says why."""


def fail(msg):
    return {'isdone': False, 'msg': msg}


def skill(func=None, extra_keys=()):
    """Make `func(node, **params)` a robot_agent skill that returns a dict and never raises.

    A parameter the skill does not know is refused: a misspelt one must not be dropped silently.
    The exception is a plan step: robot_agent adds the earlier results (always `isdone`) to its
    parameters, so there the unknown ones are ignored. `extra_keys` = names a **kwargs skill reads.
    """
    if func is None:  # used as @skill(extra_keys=...)
        return functools.partial(skill, extra_keys=extra_keys)
    # used to tell a bad call from a bug inside the skill
    signature = inspect.signature(func)

    @functools.wraps(func)
    def wrapper(node=None, **params):
        if 'isdone' in params:  # a plan step: drop what earlier steps added
            params = _own_params(signature, extra_keys, params)
        try:
            signature.bind(node, **params)
        except TypeError as exc:
            return fail('bad parameters for %s: %s' % (func.__name__, exc))
        try:
            return func(node, **params)
        except (SkillError, MotionError) as exc:
            return fail('%s: %s' % (func.__name__, exc))
        except Exception as exc:  # a bug or a strange reply: still a failed step, not a crash
            return fail('%s: software error: %r' % (func.__name__, exc))

    return wrapper


def _own_params(signature, extra_keys, params):
    """The parameters of a plan step that belong to this skill."""
    # named parameters, not the **kwargs catch-all itself
    named = {name for name, p in signature.parameters.items() if p.kind is not p.VAR_KEYWORD}
    return {name: value for name, value in params.items() if name in named or name in extra_keys}


def number(value, name):
    """A finite float from a number or its text (CLI parameters arrive as text)."""
    try:
        result = math.nan if isinstance(value, bool) else float(value)
    except (TypeError, ValueError, OverflowError):
        result = math.nan
    if not math.isfinite(result):
        raise SkillError('%s must be a finite number, got %r' % (name, value))
    return result


def numbers(params, allowed):
    """{name: float} of keyword parameters whose names are all in `allowed`."""
    # a typo must not become a smaller move
    unknown = sorted(set(params) - set(allowed))
    if unknown:
        raise SkillError('unknown parameter(s) %s (known: %s)' % (', '.join(unknown), ', '.join(allowed)))
    return {name: number(value, name) for name, value in params.items()}


def speed_scale(speed):
    """The fraction of the robot's maximum speed, in (0, 1]."""
    value = number(speed, 'speed')
    if not 0.0 < value <= 1.0:
        raise SkillError('speed must be above 0 and at most 1, got %r' % (speed,))
    return value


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
    msg = '%s done' % what if done else '%s failed (%s): %s' % (what, reply['status'], reply['message'])
    result = dict(extra, isdone=done, msg=msg, status=reply['status'])
    if not done and reply.get('code'):  # the service's failure code, one of robot_agent's FailureCode names
        result['code'] = reply['code']
    return result
