"""The ROS 2 topic names and publish rate of the BG2 sim cameras: a thin view of the `camera_topics` section of
configs/site_connections.yaml (data, not code).

Used by the scene server (publisher) and by site.py (the BG2 sim's ros_topic connections), so both sides name the same topics.
"""
import os
from pathlib import Path

import yaml

from aiworker_robot import site_connections

DATA_FILE = site_connections.DATA_FILE  # the declared data, the one file of the real and the sim site
RATE_VARIABLE = 'AIWORKER_CAMERA_HZ'  # overrides rate_hz of the data file


def load(path=None):
    """Return {key: value} of the data file's camera_topics section (the source and ref labels stay in the file)."""
    data = yaml.safe_load(Path(path or DATA_FILE).read_text(encoding='utf-8'))['camera_topics']
    return {key: fact['value'] for key, fact in data.items()}


def topic_for(camera, path=None):
    """The image topic of scene camera `camera`, e.g. /aiworker/head_cam/image_raw."""
    cfg = load(path)
    return cfg['pattern'].format(namespace=cfg['namespace'].rstrip('/'), camera=camera)


def frame_id_for(camera, path=None):
    """The frame_id written into the header of the images of `camera`."""
    return load(path)['frame_id_pattern'].format(camera=camera)


def encoding(path=None):
    """The ROS image encoding of the published frames (rgb8)."""
    return load(path)['encoding']


def rate_hz(env=None, path=None):
    """Publish rate in Hz: the variable AIWORKER_CAMERA_HZ if set, else the data file; a rate that is not > 0 is refused."""
    env = os.environ if env is None else env
    value = float(env.get(RATE_VARIABLE) or load(path)['rate_hz'])
    if value <= 0:
        raise ValueError('%s must be > 0, got %r' % (RATE_VARIABLE, value))
    return value
