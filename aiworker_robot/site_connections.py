"""Reader of configs/site_connections.yaml: the dashboard connections of the real site and the two sim sites (data, not code).

real_topics.py is a thin view of the same file; site.py turns these entries into robot_agent connections. Locations: `real` (the SG2's
robot), `sim` (the SG2 in MuJoCo) and `bg2_sim` (the BG2 in MuJoCo: the same list without what a BG2 does not have).
"""
from pathlib import Path

import yaml

DATA_FILE = Path(__file__).resolve().parent / 'configs' / 'site_connections.yaml'  # the declared data
LOCATIONS = ('real', 'sim', 'bg2_sim')  # the locations of the file
SIM_LOCATIONS = ('sim', 'bg2_sim')  # the ones that run in a simulator: they get the sim-only connections


def load_raw(path=None):
    """The whole data file as a dict (every fact still carries its source and ref)."""
    return yaml.safe_load(Path(path or DATA_FILE).read_text(encoding='utf-8'))


def _values(section):
    """{name: value} of a section of facts, keeping the `backend` of each entry next to its value."""
    return {name: dict(fact['value'], backend=fact['backend']) for name, fact in section.items()}


def location(which, path=None):
    """The value of location `which`: its name, its backend note and (sims) the robots it runs for."""
    if which not in LOCATIONS:  # a misspelt location must not pass silently
        raise ValueError('location %r: use one of %s' % (which, ', '.join(LOCATIONS)))
    return load_raw(path)['site_connections']['locations'][which]['value']


def common_entries(path=None):
    """The connections the real robot and the sims have: {name: {topic, interface, decode, backend[, camera]}}, in dashboard order."""
    return _values(load_raw(path)['site_connections']['connections'])


def sim_only_entries(path=None):
    """The extra connections of the sim locations only (the overview camera)."""
    return _values(load_raw(path)['site_connections']['sim_only'])


def command_entries(path=None):
    """The command (publisher) connections of the real robot: {name: {topic, interface, encode, guard, backend}}."""
    return _values(load_raw(path)['site_connections'].get('commands', {}))


def entries_for(which, path=None):
    """The connections of location `which`: the common ones (minus what the location leaves out), then (sims) the sim_only ones."""
    entries = common_entries(path)
    if which in SIM_LOCATIONS:  # the real robot has no overview camera
        entries.update(sim_only_entries(path))
    for name in location(which, path).get('leaves_out', ()):  # e.g. a BG2: no odom, no scan, no SLAM map
        del entries[name]
    return entries


def all_names(path=None):
    """Every connection name the data file writes (common and sim only): the names a restart rewrites."""
    return [*common_entries(path), *sim_only_entries(path), *command_entries(path)]
