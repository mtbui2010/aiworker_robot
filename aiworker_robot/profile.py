"""The robot facts of a profile (profile/<name>.yaml), read through robot_body's `load_profile`: the ONE reader.

robot_body parses the file (`extends`, merge, the source/ref rules of every fact, limits, poses). This module only
gives the callers their shapes: `load_body` the RobotProfile, `load` its `hardware_facts` as a plain dict tree, and
`value`/`has`/`get_fact` to read a fact by dotted path. A fact that is missing or null is never guessed.
"""
import re
from pathlib import Path

PROFILE_DIR = Path(__file__).resolve().parent.parent / 'profile'  # default profile folder
SOURCES = ('sourced', 'assumed')  # the source labels a fact may carry (robot_body checks them)
BASE_TYPES = ('none', 'swerve')  # allowed mobile-base types
CAPABILITIES = (  # known capability names; a skill needing a missing one is switched off
    'arms_bimanual', 'lift', 'gripper_parallel', 'head_camera', 'wrist_cameras', 'base_motion')
REQUIRED = (  # dotted paths of facts the skills need; every profile must state them (the value may be null)
    'variant', 'arms.count', 'arms.joints_per_arm', 'arms.joint_names', 'grippers.count',
    'lift.dof', 'base.type', 'action.dim', 'action.names', 'action.units', 'state.dim',
    'state.names', 'state.units', 'capabilities', 'limits.payload_kg_both_arms', 'fps',
    'sim.model')
_NAME_RE = re.compile(r'^[a-z0-9_]+$')  # profile names are plain file stems


class ProfileError(ValueError):
    """The profile is missing, broken, or lacks a fact the skills need."""


def is_fact(node):
    """A fact is a dict that carries a 'value' key."""
    return isinstance(node, dict) and 'value' in node


def path_of(name, directory=None):
    """The file profile/<name>.yaml; ProfileError for a name that is not a plain file stem."""
    if not _NAME_RE.match(str(name)):
        raise ProfileError('bad profile name %r' % (name,))
    return (Path(directory) if directory else PROFILE_DIR) / (str(name) + '.yaml')


def load_body(name, directory=None):
    """The checked robot_body RobotProfile of profile/<name>.yaml (the only place the file is read)."""
    path = path_of(name, directory)
    if not path.is_file():
        raise ProfileError('profile file not found: %s' % path)
    try:
        from robot_body.profile.loader import load_profile  # noqa: PLC0415  (robot_body is a dependency of the repo)
        from robot_body.profile.schema import ProfileError as BodyError  # noqa: PLC0415
    except ImportError as err:  # no robot_body on the path: say so, do not guess
        raise ProfileError('profile %r needs robot_body (set PYTHONPATH or ROBOT_BODY_DIR): %s' % (name, err)) from err
    try:
        return load_profile(path)  # raises BodyError with every reason
    except BodyError as err:
        raise ProfileError('profile %r invalid:\n  %s' % (name, str(err).replace('; ', '\n  '))) from err


TOO_OLD = 'robot_body is too old: needs robot_body.profile.schema.fact_tree_dict (merge robot_body ros-all)'


def require_fact_tree_dict():
    """robot_body's `fact_tree_dict`; ProfileError with one actionable sentence when this robot_body has not got it.

    `make run` picks robot_body main, which has not got it until robot_body ros-all is merged: the start path checks this
    first, so that the owner reads what to do instead of an ImportError traceback."""
    try:
        from robot_body.profile.schema import fact_tree_dict  # noqa: PLC0415
    except ModuleNotFoundError as err:  # no robot_body at all, a different problem from an old one
        raise ProfileError('robot_body is not importable (set PYTHONPATH or ROBOT_BODY_DIR): %s' % err) from err
    except ImportError as err:  # robot_body is there but the function is not
        raise ProfileError(TOO_OLD) from err
    return fact_tree_dict


def tree_of(body):
    """The `hardware_facts` of a RobotProfile as a plain {key: fact-dict or group} tree."""
    return require_fact_tree_dict()(body.hardware_facts)


def checked_tree(body):
    """The `hardware_facts` tree of a RobotProfile, after the check of the facts the skills need."""
    tree = tree_of(body)
    problems = check(tree)
    if problems:
        raise ProfileError('profile %r invalid:\n  %s' % (body.name, '\n  '.join(problems)))
    return tree


def load(name, directory=None):
    """The checked fact tree (`hardware_facts`) of profile/<name>.yaml as a plain dict."""
    return checked_tree(load_body(name, directory))


def check(profile):
    """Return a list of problems with the facts the skills rely on (empty = valid); the labels are robot_body's rule."""
    problems = []
    for path in REQUIRED:
        if not is_fact(get_fact(profile, path)):
            problems.append('missing required fact: %s' % path)
    return problems + _check_values(profile)


def _check_values(profile):
    """Check the value rules of the few facts the code relies on."""
    problems = []
    base_type = value(profile, 'base.type')
    if base_type is not None and base_type not in BASE_TYPES:
        problems.append('base.type must be one of %s, got %r' % (BASE_TYPES, base_type))
    caps = value(profile, 'capabilities')
    if caps is not None:
        unknown = [c for c in caps if c not in CAPABILITIES]
        if not isinstance(caps, list) or unknown:
            problems.append('capabilities must be a list of %s; unknown: %s' % (CAPABILITIES, unknown))
        elif 'base_motion' in caps and base_type == 'none':
            problems.append('capability base_motion needs base.type other than none')
    return problems


def get_fact(profile, path):
    """Return the node at a dotted path, or None when any part is missing."""
    node = profile
    for part in path.split('.'):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node


def value(profile, path, default=None):
    """Return the value of a fact; `default` when the fact is missing or its value is null."""
    fact = get_fact(profile, path)
    if not is_fact(fact) or fact['value'] is None:
        return default
    return fact['value']


def has(profile, capability):
    """True when the profile lists the capability; unknown or missing means False (feature off)."""
    return capability in (value(profile, 'capabilities') or [])
