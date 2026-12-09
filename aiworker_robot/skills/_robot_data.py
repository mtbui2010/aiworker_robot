"""The robot facts the motion skills use, read from profile/<name>.yaml (nothing is repeated in code).

The profile is ffw_sg2 (the default robot) unless the environment variable AIWORKER_PROFILE names another one (ffw_bg2).

Joint limits, home and named poses come from the robot_body section; gripper and head facts from
`hardware_facts`. A fact that is missing or null makes the skill refuse; it is never guessed.
"""
import functools
import math
import os

from ._common import SkillError

LIFT_JOINT = 'lift_joint'  # the one prismatic joint: a taught pose gives it in metres, not degrees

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


def configured(group, key):
    """The dict under `key` of the live config group `group` (common layer + site keys); {} without robot_agent or entries."""
    try:
        from robot_agent import skill_configs  # noqa: PLC0415  (a bare script has none)
    except ImportError:
        return {}
    value = getattr(skill_configs, group, None)  # robot_agent hands out a live proxy, not a dict
    entries = value.get(key) if hasattr(value, 'get') else None
    return entries if isinstance(entries, dict) else {}


def taught_poses():
    """{pose name: {joint: degrees}} of the live ARM_CONFIGS."""
    return configured('ARM_CONFIGS', 'poses')


ARM_SIDES = {'left': 'arm_l_joint', 'right': 'arm_r_joint'}  # the list keys of a taught pose -> joint name prefix
LIST_KEYS = {'head': ('head_joint1', 'head_joint2')}  # other list keys -> the joints, in order
ARM_JOINTS = 7  # joints in an arm list


def _per_joint(name, entry):
    """A taught pose as {joint: degrees}: the list form ('left', 'right', 'head', 'lift') opened, per-joint names kept."""
    joints = {}
    for key, value in (entry or {}).items():
        if key in ARM_SIDES or key in LIST_KEYS:
            names = ['%s%d' % (ARM_SIDES[key], i + 1) for i in range(ARM_JOINTS)] if key in ARM_SIDES else LIST_KEYS[key]
            if not isinstance(value, (list, tuple)) or len(value) != len(names):
                raise SkillError('ARM_CONFIGS pose %r: %s must be a list of %d numbers (degrees), got %r' % (name, key, len(names), value))
            joints.update(zip(names, value))
        else:
            joints[LIFT_JOINT if key == 'lift' else key] = value  # 'lift' is metres; any other key is a joint name
    return joints


def _taught_radians(name, entry):
    """One taught pose in radians (metres for the lift); a joint the profile lacks or a value outside its limits is refused."""
    values = {}
    for joint_name, degrees in _per_joint(name, entry).items():
        if isinstance(degrees, bool) or not isinstance(degrees, (int, float)):
            raise SkillError('ARM_CONFIGS pose %r: %s must be a number (degrees), got %r' % (name, joint_name, degrees))
        low, high = limits(joint_name)  # refuses a joint the profile does not have
        value = float(degrees) if joint_name == LIFT_JOINT else math.radians(degrees)  # the lift is metres, not degrees
        if not low - 1e-9 <= value <= high + 1e-9:
            raise SkillError('ARM_CONFIGS pose %r: %s = %s is outside the limits %.3f..%.3f' % (name, joint_name, degrees, low, high))
        values[joint_name] = value
    return values


def pose(name):
    """{joint: position} of every joint in a named pose; joints the pose does not list stay at home.

    The profile gives the pose; the taught ARM_CONFIGS pose of the same name (degrees) replaces the joints it lists."""
    body = _profile()[0]  # the robot_body section holds poses and joints
    named = body.poses
    taught = taught_poses()
    if name != HOME_POSE and name not in named and name not in taught:
        known = ', '.join(sorted(set(named) | set(taught) | {HOME_POSE}))
        raise SkillError('unknown pose %r (known: %s)' % (name, known))
    homes = {joint.name: joint.home.value for joint in body.joints}
    values = dict(homes, **(named.get(name) or {}))  # home, then the profile's pose
    values.update(_taught_radians(name, taught.get(name)))  # then the joints the operator taught
    return values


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
