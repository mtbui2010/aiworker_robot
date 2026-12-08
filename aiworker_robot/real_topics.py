"""The topics the dashboard of the REAL robot listens to: a thin view of configs/site_connections.yaml (data, not code).

Kept for its public functions; the file is read by aiworker_robot/site_connections.py and shared with the SG2 sim site.
"""
from aiworker_robot import site_connections

DATA_FILE = site_connections.DATA_FILE  # the declared data, the same file as the SG2 sim site's


def load(path=None):
    """The real location as {'location': name, 'cameras': {name: {topic, interface}}, 'state': {name: {topic, interface, decode}}}."""
    entries = site_connections.entries_for('real', path)
    cameras = {name: {'topic': spec['topic'], 'interface': spec['interface']} for name, spec in entries.items() if spec.get('camera')}
    state = {name: {key: spec[key] for key in ('topic', 'interface', 'decode')} for name, spec in entries.items()
             if not spec.get('camera')}  # the source and ref stay in the file
    return {'location': location(path), 'cameras': cameras, 'state': state}


def location(path=None):
    """The name of the real robot's location (sg2_yujin)."""
    return site_connections.location('real', path)['name']
