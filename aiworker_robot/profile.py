"""Load and check robot profiles (profile/<name>.yaml); all robot data lives in those files."""
import re
from pathlib import Path

import yaml

PROFILE_DIR = Path(__file__).resolve().parent.parent / 'profile'  # default profile folder
SOURCES = ('sourced', 'assumed')  # allowed source labels
BASE_TYPES = ('none', 'swerve')  # allowed mobile-base types
CAPABILITIES = (  # known capability names; a skill needing a missing one is switched off
    'arms_bimanual', 'lift', 'gripper_parallel', 'head_camera', 'wrist_cameras', 'base_motion')
REQUIRED = (  # dotted paths of facts every profile must have (the value may be null)
    'variant', 'arms.count', 'arms.joints_per_arm', 'arms.joint_names', 'grippers.count',
    'lift.dof', 'base.type', 'action.dim', 'action.names', 'action.units', 'state.dim',
    'state.names', 'state.units', 'capabilities', 'limits.payload_kg_both_arms', 'fps',
    'sim.model')
FACTS_KEY = 'hardware_facts'  # a file may keep the fact tree under this key, next to another schema
_NAME_RE = re.compile(r'^[a-z0-9_]+$')  # profile names are plain file stems


class ProfileError(ValueError):
    """The profile is missing data or breaks the schema."""


def is_fact(node):
    """A fact is a dict that carries a 'value' key."""
    return isinstance(node, dict) and 'value' in node


def load(name, directory=None):
    """Return the resolved (base merged) and checked profile dict."""
    profile = _resolve(name, Path(directory) if directory else PROFILE_DIR, ())
    problems = check(profile)
    if problems:
        raise ProfileError('profile %r invalid:\n  %s' % (name, '\n  '.join(problems)))
    return profile


def _resolve(name, directory, chain):
    """Read one profile file and merge it over its `extends:` profile, if any."""
    if not _NAME_RE.match(str(name)):
        raise ProfileError('bad profile name %r' % (name,))
    if name in chain:
        raise ProfileError('extends cycle: %s' % ' -> '.join(chain + (name,)))
    path = directory / (name + '.yaml')
    if not path.is_file():
        raise ProfileError('profile file not found: %s' % path)
    data = yaml.safe_load(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict):
        raise ProfileError('%s: top level must be a mapping' % path)
    data = data.get(FACTS_KEY, data)  # a mixed file: only its fact tree is this loader's data
    base_name = data.pop('extends', None)  # `extends` = parent profile (`base` is the robot's base)
    if base_name is None:
        return data
    return merge(_resolve(base_name, directory, chain + (name,)), data)


def merge(base, child):
    """Deep-merge child over base; a fact or a plain value in the child replaces the base's."""
    if is_fact(child) or not isinstance(child, dict) or not isinstance(base, dict):
        return child
    merged = dict(base)
    for key, value in child.items():
        merged[key] = merge(base[key], value) if key in base else value
    return merged


def check(profile):
    """Return a list of problems (empty = valid)."""
    problems = []
    _check_labels(profile, '', problems)
    for path in REQUIRED:
        if not is_fact(get_fact(profile, path)):
            problems.append('missing required fact: %s' % path)
    problems += _check_values(profile)
    return problems


def _check_labels(node, path, problems):
    """Every leaf must sit inside a fact with a source label and a non-empty ref."""
    if is_fact(node):
        if node.get('source') not in SOURCES:
            problems.append('%s: source must be one of %s' % (path, SOURCES))
        if not str(node.get('ref') or '').strip():
            problems.append('%s: ref (where the value came from) is required' % path)
        return
    if not isinstance(node, dict):
        problems.append('%s: bare value, wrap it as {value, source, ref}' % path)
        return
    for key, child in node.items():
        _check_labels(child, (path + '.' + str(key)).lstrip('.'), problems)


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
