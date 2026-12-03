"""The robot facts the motion skills use, read from profile/ffw_bg2.yaml (nothing is repeated in code).

Joint limits, home and named poses come from the robot_body section; gripper and head facts from
`hardware_facts`. A fact that is missing or null makes the skill refuse; it is never guessed.
"""
import functools

from ._common import SkillError

PROFILE_NAME = 'ffw_bg2'
HOME_POSE = 'home'  # the pose made of every joint's `home` fact


@functools.lru_cache(maxsize=None)
def _profile():
    """(whole yaml file, checked hardware fact tree)."""
    import yaml  # lazy, as aiworker_robot.profile needs it: importing the skills stays stdlib only

    from aiworker_robot import profile
    text = (profile.PROFILE_DIR / (PROFILE_NAME + '.yaml')).read_text(encoding='utf-8')
    return yaml.safe_load(text), profile.load(PROFILE_NAME)


def _joint(name):
    for joint in _profile()[0]['joints']:
        if joint['name'] == name:
            return joint
    raise SkillError('the profile has no joint %s' % name)


def limits(name):
    """(lower, upper) of a joint, rad or m."""
    joint = _joint(name)
    return joint['lower']['value'], joint['upper']['value']


def home(name):
    """The home position of a joint, rad or m."""
    return _joint(name)['home']['value']


def clip(name, value):
    """(value inside the joint limits, note for the message: '' when nothing was changed)."""
    low, high = limits(name)
    clipped = min(max(value, low), high)
    return clipped, '' if clipped == value else ' (clipped to the limit of %s)' % name


def pose(name):
    """{joint: position} of every joint in a named pose; joints the pose does not list stay at home."""
    # the robot_body section holds poses and joints
    data = _profile()[0]
    named = data.get('poses') or {}
    if name != HOME_POSE and name not in named:
        known = ', '.join(sorted(set(named) | {HOME_POSE}))
        raise SkillError('unknown pose %r (known: %s)' % (name, known))
    homes = {joint['name']: joint['home']['value'] for joint in data['joints']}
    return dict(homes, **(named.get(name) or {}))


def fact(path):
    """The value of a hardware fact by dotted path."""
    from aiworker_robot import profile
    value = profile.value(_profile()[1], path)
    if value is None:
        raise SkillError('the profile does not state %s' % path)
    return value
