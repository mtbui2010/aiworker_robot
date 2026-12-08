"""The robot facts the motion skills use, read from profile/<name>.yaml (nothing is repeated in code).

The profile is ffw_sg2 (the default robot) unless the environment variable AIWORKER_PROFILE names another one (ffw_bg2).

Joint limits, home and named poses come from the robot_body section; gripper and head facts from
`hardware_facts`. A fact that is missing or null makes the skill refuse; it is never guessed.
"""
import functools
import os

from ._common import SkillError

DEFAULT_PROFILE = 'ffw_sg2'  # the default robot of this repo
PROFILE_ENV = 'AIWORKER_PROFILE'  # names another file of profile/ (ffw_bg2 for the BG2 sim)
HOME_POSE = 'home'  # the pose made of every joint's `home` fact


def profile_name():
    """The selected profile: AIWORKER_PROFILE when set and not empty, else ffw_sg2."""
    return os.environ.get(PROFILE_ENV, '').strip() or DEFAULT_PROFILE


def _profile():
    """(RobotProfile, checked hardware fact tree) of the selected profile."""
    return _load(profile_name())


@functools.lru_cache(maxsize=None)
def _load(name):
    """Read one profile by name (one read through robot_body); cached per name, so a changed environment variable takes effect."""
    from aiworker_robot import profile  # lazy: importing the skills stays stdlib only
    try:
        body = profile.load_body(name)  # checks the name (a plain file stem), the file and the schema
        return body, profile.checked_tree(body)
    except (profile.ProfileError, OSError) as err:  # a skill answers with the reason, it never crashes
        raise SkillError('profile %r (%s) cannot be read: %s' % (name, PROFILE_ENV, err)) from err


def _joint(name):
    body = _profile()[0]
    if name not in body.names():
        raise SkillError('the profile has no joint %s' % name)
    return body.joint(name)  # a robot_body JointSpec


def limits(name):
    """(lower, upper) of a joint, rad or m."""
    joint = _joint(name)
    return joint.lower.value, joint.upper.value


def home(name):
    """The home position of a joint, rad or m."""
    return _joint(name).home.value


def pose(name):
    """{joint: position} of every joint in a named pose; joints the pose does not list stay at home."""
    body = _profile()[0]  # the robot_body section holds poses and joints
    named = body.poses
    if name != HOME_POSE and name not in named:
        known = ', '.join(sorted(set(named) | {HOME_POSE}))
        raise SkillError('unknown pose %r (known: %s)' % (name, known))
    homes = {joint.name: joint.home.value for joint in body.joints}
    return dict(homes, **(named.get(name) or {}))


def group(path):
    """The facts under a dotted path as {name: value or sub-group}; {} when the profile has no such group."""
    from aiworker_robot import profile
    node = profile.get_fact(_profile()[1], path)
    return _values(node) if isinstance(node, dict) and not profile.is_fact(node) else {}


def _values(node):
    """A group of facts with every fact replaced by its value (a group inside stays a group)."""
    from aiworker_robot import profile
    return {name: child['value'] if profile.is_fact(child) else _values(child)
            for name, child in node.items() if isinstance(child, dict)}


def fact(path):
    """The value of a hardware fact by dotted path."""
    from aiworker_robot import profile
    value = profile.value(_profile()[1], path)
    if value is None:
        raise SkillError('the profile does not state %s' % path)
    return value
