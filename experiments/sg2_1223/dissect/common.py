"""Shared loading for the dissection probes: datasets, event frames, frame samples."""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
FT = Path(__import__('os').path.expandvars('$FT_ROOT'))
sys.path.insert(0, str(FT / 'analysis'))
sys.path.insert(0, str(FT / 'sg2_1223'))

import numpy as np

import trim_plan as T
from fk_sg2 import tip_cm  # noqa: F401
from lerobot.datasets.lerobot_dataset import LeRobotDataset

OUT = FT / 'sg2_1223/dissect'
ROOTS = dict(train=FT / 'data_1223/lerobot/sg2_1223_train', held=FT / 'data_1223/lerobot/sg2_1223_heldout',
             sim=FT / 'data_sim_1223/lerobot/sg2_sim_bin_1223', room=FT / 'data_room_1224/lerobot/sg2_sim_bin_room')
CAMS = ('head', 'wrist_l', 'wrist_r')


def crossing(x, start, rising):
    """First frame >= start where the gripper signal crosses the middle of its range, or None."""
    if start is None:
        return None
    mid = (x.min() + x.max()) / 2
    before, after = x[start:-1], x[start + 1:]
    hit = np.nonzero((before <= mid) & (after > mid) if rising else (before > mid) & (after <= mid))[0]
    return int(hit[0]) + 1 + start if len(hit) else None


def episodes(name):
    """{episode: state, action and the grasp, hand-over and release frames}."""
    out = {}
    for e, (state, action) in T.load(ROOTS[name]).items():
        grasp = crossing(state[:, 7], 0, True)
        right = crossing(state[:, 15], grasp, True)
        out[e] = dict(state=state, action=action, grasp=grasp, handover=right, release=crossing(state[:, 15], right, False))
    return out


class Frames:
    """Random access to the samples of one dataset by (episode, frame)."""

    def __init__(self, name):
        self.data = LeRobotDataset('local/' + ROOTS[name].name, root=ROOTS[name], video_backend='pyav')
        self.first = {}
        for i, e in enumerate(self.data.hf_dataset['episode_index']):
            self.first.setdefault(int(e), i)

    def __call__(self, episode, frame):
        return self.data[self.first[episode] + frame]
