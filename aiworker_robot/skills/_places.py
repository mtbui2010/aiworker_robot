"""The named places of the robot's site (ENV of configs/tasks.py): a name the planner uses -> a point in the base frame.

An entry with a `point` {x, y, z} is a spot where the robot puts things down: x, y on the surface and z = the height of
that surface (m, base frame). Entries without a point (a place of another kind) are not touched here.
"""
import math

ARTICLES = ('the ', 'a ', 'an ')  # a person may say "the left bench spot"


def declared():
    """The live ENV (a dashboard edit counts); empty when there is no robot_agent."""
    try:
        from robot_agent import skill_configs  # noqa: PLC0415  (a bare script has none)
    except ImportError:
        return {}
    return getattr(skill_configs, 'ENV', None) or {}  # a robot_agent without the group declares no places


def _plain(name):
    """A name as compared: trimmed, lower case, without a leading article."""
    text = ' '.join(str(name or '').lower().split())
    for article in ARTICLES:
        if text.startswith(article):
            return text[len(article):]
    return text


def lookup(name, env=None):
    """(key, entry) of the ENV entry with a `point` that `name` names (its key or one of its aliases), else None.

    ValueError when the entry's point is not three finite numbers: a wrong declaration is not guessed around."""
    env = declared() if env is None else env  # read once: the live ENV hands out new dicts at every read
    wanted = _plain(name)
    for key, entry in env.items():
        if not isinstance(entry, dict) or 'point' not in entry:
            continue
        if wanted in {_plain(key), *(_plain(alias) for alias in entry.get('aliases', []))}:
            _point(key, entry)  # checked now, so that a bad entry stops the skill before anything moves
            return key, entry
    return None


def find(name, env=None):
    """The ENV entry that `name` names (see `lookup`), else None."""
    found = lookup(name, env)
    return found[1] if found else None


def names(env=None):
    """The names of the places that have a point."""
    env = declared() if env is None else env
    return [key for key, entry in env.items() if isinstance(entry, dict) and 'point' in entry]


def _point(key, entry):
    """[x, y, z] of an entry, checked."""
    try:
        values = [float(entry['point'][axis]) for axis in 'xyz']
    except (KeyError, TypeError, ValueError) as err:
        raise ValueError('place %r: its point must be x, y, z numbers (%s)' % (key, err)) from err
    if not all(math.isfinite(value) for value in values):
        raise ValueError('place %r: its point must be finite numbers, got %s' % (key, values))
    return values


def centre_on(entry, half_height):
    """Where the centre of a held object ends up when it stands on the place: x, y, and the surface plus its half height."""
    x, y, surface = _point('', entry)
    return [x, y, round(surface + half_height, 4)]
