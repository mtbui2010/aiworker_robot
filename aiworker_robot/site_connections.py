"""Reader of configs/site_connections.yaml: the dashboard connections of the real site and the SG2 sim site (data, not code).

camera_topics.py and real_topics.py are thin views of the same file; site.py turns these entries into robot_agent connections.
"""
from pathlib import Path

import yaml

DATA_FILE = Path(__file__).resolve().parent / 'configs' / 'site_connections.yaml'  # the declared data
LOCATIONS = ('real', 'sim')  # the two locations of the file


def load_raw(path=None):
    """The whole data file as a dict (every fact still carries its source and ref)."""
    return yaml.safe_load(Path(path or DATA_FILE).read_text(encoding='utf-8'))


def _values(section):
    """{name: value} of a section of facts, keeping the `backend` of each entry next to its value."""
    return {name: dict(fact['value'], backend=fact['backend']) for name, fact in section.items()}


def location(which, path=None):
    """The value of location `which` ('real' or 'sim'): its name, its backend note and (sim) the robots it runs for."""
    if which not in LOCATIONS:  # a misspelt location must not pass silently
        raise ValueError('location %r: use one of %s' % (which, ', '.join(LOCATIONS)))
    return load_raw(path)['site_connections']['locations'][which]['value']


def common_entries(path=None):
    """The connections both locations have: {name: {topic, interface, decode, backend[, camera]}}, in dashboard order."""
    return _values(load_raw(path)['site_connections']['connections'])


def sim_only_entries(path=None):
    """The extra connections of the sim location only (the overview camera)."""
    return _values(load_raw(path)['site_connections']['sim_only'])


def entries_for(which, path=None):
    """The connections of location `which`: the common ones, then (sim only) the sim_only ones."""
    entries = common_entries(path)
    if which == 'sim':  # the real robot has no overview camera
        entries.update(sim_only_entries(path))
    elif which != 'real':
        raise ValueError('location %r: use one of %s' % (which, ', '.join(LOCATIONS)))
    return entries


def all_names(path=None):
    """Every connection name the data file writes (common and sim only): the names a restart rewrites."""
    return [*common_entries(path), *sim_only_entries(path)]
