"""The robot facts the motion skills use, read from profile/<name>.yaml (nothing is repeated in code).

The profile is ffw_bg2 unless the environment variable AIWORKER_PROFILE names another one (ffw_sg2 for the real robot).

Joint limits, home and named poses come from the robot_body section; gripper and head facts from
`hardware_facts`. A fact that is missing or null makes the skill refuse; it is never guessed.
"""
import functools
import os

from ._common import SkillError

DEFAULT_PROFILE = 'ffw_bg2'  # what every sim run uses
PROFILE_ENV = 'AIWORKER_PROFILE'  # names another file of profile/ (ffw_sg2 for the real robot)
HOME_POSE = 'home'  # the pose made of every joint's `home` fact


def profile_name():
    """The selected profile: AIWORKER_PROFILE when set and not empty, else ffw_bg2."""
    return os.environ.get(PROFILE_ENV, '').strip() or DEFAULT_PROFILE


def _profile():
    """(whole yaml file, checked hardware fact tree) of the selected profile."""
    return _load(profile_name())


@functools.lru_cache(maxsize=None)
def _load(name):
    """Read one profile by name; cached per name, so a changed environment variable takes effect."""
    import yaml  # lazy, as aiworker_robot.profile needs it: importing the skills stays stdlib only

    from aiworker_robot import profile
    try:
        facts = profile.load(name)  # checks the name (a plain file stem), the file and the schema
        text = (profile.PROFILE_DIR / (name + '.yaml')).read_text(encoding='utf-8')
        return yaml.safe_load(text), facts
    except (profile.ProfileError, OSError) as err:  # a skill answers with the reason, it never crashes
        raise SkillError('profile %r (%s) cannot be read: %s' % (name, PROFILE_ENV, err)) from err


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
