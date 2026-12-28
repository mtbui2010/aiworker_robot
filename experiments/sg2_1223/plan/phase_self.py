"""Phase-mixed actions where the MODEL says which representation its chunk uses (task text unchanged, no rule at inference).

The action has two more dimensions, left_relative and right_relative, constant over a chunk: the representation of its first
frame, from the phase labels of phase.py (training only). They are not data-normalised: 0/1 is given to the model as -1/+1,
which has the scale of the other normalised dimensions whatever their share in the data. At inference one decision per chunk:
the flag means over the chunk, threshold 0.5 (0 in model units); if both pass, the larger one. The joints of that arm are
then converted back with that representation's statistics and the current state. The state has no flags.
"""
import json
from pathlib import Path

import numpy as np

import phase

FLAGS = ('left_relative', 'right_relative')
ACTION_DIM = 16 + len(FLAGS)
HIDE = 0.0                                              # state hiding probability, set by install_dataset


def flags(rep):
    """The two flag values of a representation, in model units."""
    return np.array([1.0 if rep == 1 else -1.0, 1.0 if rep == 2 else -1.0])


def decide(output):
    """Representation announced by one predicted chunk (steps, ACTION_DIM)."""
    left, right = output[:, 16:ACTION_DIM].mean(0)
    if max(left, right) <= 0:
        return 0
    return 1 if left >= right else 2


def decode(output, state, record):
    """One predicted chunk -> (absolute joints (steps, 16), representation it announced)."""
    rep = decide(output)
    return phase.to_joints(output[:, :16], rep, state, record), rep


def widen(meta):
    """Tell lerobot that the action of this training set has the two flags: feature shape, names and identity statistics."""
    action = meta.info.features['action']
    if list(action['shape']) == [16]:
        action['shape'] = [ACTION_DIM]
        action['names'] = list(action['names']) + list(FLAGS)
    meta.stats['action'] = {**meta.stats['action'], 'mean': np.zeros(ACTION_DIM), 'std': np.ones(ACTION_DIM),
                            'min': -np.ones(ACTION_DIM), 'max': np.ones(ACTION_DIM)}


def install_dataset(path, hide_probability):
    """Training datasets give the mixed, already normalised joints plus the flags, and then hide the state."""
    import torch
    from lerobot.datasets.lerobot_dataset import LeRobotDataset

    global HIDE
    HIDE = hide_probability
    record = json.loads(Path(path).read_text())
    table = {int(e): p for e, p in record['phases'].items()}
    mean, std = np.array(record['mean']), np.array(record['std'])
    inner = LeRobotDataset.__getitem__

    def getitem(self, index):
        item = inner(self, index)
        if self.image_transforms is None:
            return item
        rep = phase.REP_OF[table[int(item['episode_index'])][int(item['frame_index'])]]
        state = item['observation.state']
        current = state.reshape(-1, state.shape[-1])[-1]
        action = item['action']
        joints = action - current * torch.as_tensor(phase.mask(rep), dtype=action.dtype)
        joints = (joints - torch.as_tensor(mean[rep], dtype=action.dtype)) / torch.as_tensor(std[rep], dtype=action.dtype)
        said = torch.as_tensor(flags(rep), dtype=action.dtype).expand(len(action), len(FLAGS))
        item['action'] = torch.cat([joints, said], dim=1)
        if torch.rand(1).item() < HIDE:
            hidden = torch.as_tensor(np.asarray(self.meta.stats['observation.state']['mean']), dtype=state.dtype)
            item['observation.state'] = hidden.reshape(current.shape).expand_as(state).clone()
        return item

    LeRobotDataset.__getitem__ = getitem
