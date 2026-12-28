"""Phase-mixed actions: which representation a chunk uses, decided only from the joint and gripper states seen so far.

START    (absolute)       until the left hand is 10 cm from where it started
GRASP    (left relative)  until the left gripper closes
CARRY    (absolute)       until the right hand is 10 cm from where it waited, that is where it was as the left gripper closed
HANDOVER (right relative) until the right gripper closes
AFTER    (absolute)       carry to the bin and release
Only the aiming arm is relative; the other arm and both grippers stay absolute. A chunk takes the phase of its first frame.
The waiting pose is not the episode's start pose: in all 78 training demos the right arm moves to a ready pose before the
left grasp (10 cm from its start long before), rests there, and leaves it about 2 s after the grasp.

usage: phase.py prepare NAME all|strip    writes plan/phase_data/NAME.json: phases per training frame and the statistics
"""
import json
import os
import sys
from pathlib import Path

import numpy as np

FT = Path(__import__('os').path.expandvars('$FT_ROOT'))
PLAN = FT / 'sg2_1223/plan'
sys.path.insert(0, str(FT / 'analysis'))
sys.path.insert(0, str(FT / 'sg2_1223'))

TRAIN = Path(os.environ.get('PHASE_TRAIN') or FT / 'data_1223/lerobot/sg2_1223_train')
HELD = FT / 'data_1223/lerobot/sg2_1223_heldout'
NAMES = ('start', 'grasp', 'carry', 'handover', 'after')
REPS = ('absolute', 'left relative', 'right relative')
REP_OF = (0, 1, 0, 2, 0)                              # phase -> representation
ARM = {1: slice(0, 7), 2: slice(8, 15)}               # representation -> relative joints
MOVED_CM = 10.0
CHUNK = 50
PROMPT = 'bin the green bottle'
HIDE = 0.0                                            # state hiding probability, set by install_dataset


def gripper_thresholds():
    """Closed-gripper thresholds of the left and right gripper, from the training set (known before a run)."""
    import trim_plan as T

    state = np.concatenate([s for s, _ in T.load(TRAIN).values()])
    return [float((state[:, i].min() + state[:, i].max()) / 2) for i in (7, 15)]


def phases(state, thresholds):
    """Phase index of every frame of one episode; each frame uses only the frames up to it."""
    from fk_sg2 import tip_cm

    left = np.linalg.norm(tip_cm('l', state[:, 0:7]) - tip_cm('l', state[0, 0:7]), axis=1)
    right = tip_cm('r', state[:, 8:15])
    waiting = {}                                   # right hand position as the left gripper closed
    leave = (lambda t: left[t] >= MOVED_CM, lambda t: state[t, 7] > thresholds[0],
             lambda t: np.linalg.norm(right[t] - waiting['at']) >= MOVED_CM, lambda t: state[t, 15] > thresholds[1])
    out, phase = np.zeros(len(state), int), 0
    for t in range(len(state)):
        while phase < 4 and leave[phase](t):
            phase += 1
            if phase == 2:
                waiting['at'] = right[t]
        out[t] = phase
    return out


def mask(rep):
    """1 where the joint is relative in this representation."""
    out = np.zeros(16)
    if rep:
        out[ARM[rep]] = 1
    return out


def prepare(name, subset):
    """Phases of the training frames and per-representation statistics: the plain absolute statistics everywhere, except the
    relative arm, whose statistics are those of (action - state) over the chunks that start in that representation."""
    import trim_plan as T

    episodes = None
    if subset == 'strip':
        episodes = json.loads((PLAN / 'strip_episodes.json').read_text())['kept_train_episodes']
    thresholds = gripper_thresholds()
    data = {e: v for e, v in T.load(TRAIN).items() if episodes is None or e in episodes}
    table, absolute, relative = {}, [], {1: [], 2: []}
    counts = np.zeros(5, int)
    for episode, (state, action) in data.items():
        table[episode] = phases(state, thresholds)
        counts += np.bincount(table[episode], minlength=5)
        absolute.append(action)
        index = np.arange(len(state))[:, None] + np.arange(CHUNK)
        for rep in (1, 2):
            starts = np.nonzero([REP_OF[p] == rep for p in table[episode]])[0]
            chunk = action[np.minimum(index[starts], len(state) - 1)] - (state[starts] * mask(rep))[:, None]
            relative[rep].append(chunk[index[starts] < len(state)])
    absolute = np.concatenate(absolute)
    mean = np.tile(absolute.mean(0), (3, 1))
    std = np.tile(absolute.std(0), (3, 1))
    for rep in (1, 2):
        values = np.concatenate(relative[rep])
        mean[rep, ARM[rep]] = values.mean(0)[ARM[rep]]
        std[rep, ARM[rep]] = values.std(0)[ARM[rep]]
    std = np.maximum(std, 1e-3)
    record = dict(subset=subset, episodes=sorted(data), thresholds=thresholds, mean=mean.tolist(), std=std.tolist(),
                  frames_per_phase=dict(zip(NAMES, counts.tolist())), phases={str(e): p.tolist() for e, p in table.items()})
    (PLAN / 'phase_data').mkdir(exist_ok=True)
    (PLAN / 'phase_data' / (name + '.json')).write_text(json.dumps(record))
    print('[phase] %s: %d episodes, frames per phase %s' % (name, len(data), record['frames_per_phase']))
    for rep in (1, 2):
        print('[phase] %-14s std of the relative arm %s (absolute %s)' % (
            REPS[rep], np.round(std[rep, ARM[rep]], 3).tolist(), np.round(std[0, ARM[rep]], 3).tolist()))


def install_dataset(path, hide_probability):
    """Training datasets give the mixed, already normalised action, the representation in the task text, and then hide the
    state: the target is computed from the true state, the model sees the mean state with this probability."""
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
        rep = REP_OF[table[int(item['episode_index'])][int(item['frame_index'])]]
        state = item['observation.state']
        current = state.reshape(-1, state.shape[-1])[-1]
        action = item['action'] - current * torch.as_tensor(mask(rep), dtype=state.dtype)
        item['action'] = (action - torch.as_tensor(mean[rep], dtype=action.dtype)) / torch.as_tensor(std[rep],
                                                                                                    dtype=action.dtype)
        item['task'] = '%s, %s' % (item['task'], REPS[rep])
        if torch.rand(1).item() < HIDE:
            hidden = torch.as_tensor(np.asarray(self.meta.stats['observation.state']['mean']), dtype=state.dtype)
            item['observation.state'] = hidden.reshape(current.shape).expand_as(state).clone()
        return item

    LeRobotDataset.__getitem__ = getitem


def to_joints(output, rep, state, record):
    """Model output (normalised, mixed) -> absolute joints, using the true state at the chunk start."""
    return output * np.array(record['std'])[rep] + np.array(record['mean'])[rep] + state * mask(rep)


if __name__ == '__main__':
    assert sys.argv[1] == 'prepare' and sys.argv[3] in ('all', 'strip'), 'usage: phase.py prepare NAME all|strip'
    sys.dont_write_bytecode = True
    os.environ.setdefault('CUDA_VISIBLE_DEVICES', '')
    # runs dropped by a later decision: the chain that lists them gets a failure here instead of training them
    skip = PLAN / 'phase_skip.txt'
    if skip.exists() and sys.argv[2] in skip.read_text().split() and os.environ.get('PHASE_ALLOW') != '1':
        sys.exit('[phase] %s is listed in %s: not run by this chain' % (sys.argv[2], skip.name))
    if sys.argv[2].startswith('smolvla_phase_mix'):      # no override: phase_self.py replaced the text-suffix model
        sys.exit('[phase] %s is not run: replaced by the phase-self model (chain_self.sh)' % sys.argv[2])
    prepare(sys.argv[2], sys.argv[3])
