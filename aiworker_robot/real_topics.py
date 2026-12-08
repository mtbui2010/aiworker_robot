"""The topics the dashboard of the REAL robot listens to, read from configs/real_topics.yaml (data, not code).

Used by site.py to write the connections of the real location; the sim never reads it.
"""
from pathlib import Path

import yaml

DATA_FILE = Path(__file__).resolve().parent / 'configs' / 'real_topics.yaml'  # the declared data


def load(path=None):
    """The data file as {'location': name, 'cameras': {name: {topic, interface}}, 'state': {name: {topic, interface, decode}}}."""
    data = yaml.safe_load(Path(path or DATA_FILE).read_text(encoding='utf-8'))['real_topics']
    return {'location': data['location']['value'],
            'cameras': {name: fact['value'] for name, fact in data['cameras'].items()},
            'state': {name: fact['value'] for name, fact in data['state'].items()}}  # the source and ref stay in the file


def location(path=None):
    """The name of the real robot's location (sg2_yujin)."""
    return load(path)['location']
