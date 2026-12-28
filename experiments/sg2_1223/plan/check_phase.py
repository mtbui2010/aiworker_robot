"""CPU checks of phase.py before training: round trip in every phase, hidden state keeps the target, suffixes tokenise apart.

usage: check_phase.py plan/phase_data/NAME.json
"""
import json
import os
import sys
from pathlib import Path

os.environ['CUDA_VISIBLE_DEVICES'] = ''
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import numpy as np  # noqa: E402
import torch  # noqa: E402
from lerobot.datasets.lerobot_dataset import LeRobotDataset  # noqa: E402
from lerobot.transforms import ImageTransforms, ImageTransformsConfig  # noqa: E402

import phase  # noqa: E402

record = json.loads(Path(sys.argv[1]).read_text())
times = {'action': [i / 15 for i in range(phase.CHUNK)], 'observation.state': [0.0]}


def dataset():
    return LeRobotDataset('local/check', root=phase.TRAIN, delta_timestamps=times, video_backend='pyav',
                          image_transforms=ImageTransforms(ImageTransformsConfig()))


plain = dataset()
episode = record['episodes'][0]
start = int(np.nonzero(np.array(plain.hf_dataset['episode_index']) == episode)[0][0])
table = record['phases'][str(episode)]
picks = {name: start + table.index(p) + 5 for p, name in enumerate(phase.NAMES)}
recorded = {name: plain[i] for name, i in picks.items()}

phase.install_dataset(sys.argv[1], 0.0)
shown = {name: plain[i] for name, i in picks.items()}
phase.HIDE = 1.0
hidden = {name: plain[i] for name, i in picks.items()}
for name in phase.NAMES:
    # images are augmented at random, targets must not move when the state is hidden
    assert torch.allclose(hidden[name]['action'], shown[name]['action']), 'hiding changed the target: ' + name
    assert not torch.allclose(hidden[name]['observation.state'], shown[name]['observation.state']), 'state not hidden'
tasks = []
for p, name in enumerate(phase.NAMES):
    rep = phase.REP_OF[p]
    state = recorded[name]['observation.state'].reshape(-1).numpy()
    back = phase.to_joints(shown[name]['action'].numpy(), rep, state, record)
    error = float(np.abs(back - recorded[name]['action'].numpy()).max())
    relative = shown[name]['action'].numpy() * np.array(record['std'])[rep] + np.array(record['mean'])[rep]
    expected = recorded[name]['action'].numpy() - state * phase.mask(rep)
    assert np.allclose(relative, expected, atol=1e-4) and error < 1e-4, 'round trip %s: %g' % (name, error)
    assert shown[name]['task'] == '%s, %s' % (recorded[name]['task'], phase.REPS[rep])
    tasks.append(shown[name]['task'])
    print('round trip %-8s (%s): max error %.1e rad' % (name, phase.REPS[rep], error))
print('hidden state: identical targets in every phase')

from lerobot.policies.factory import make_pre_post_processors  # noqa: E402
from lerobot.configs.policies import PreTrainedConfig  # noqa: E402

BASE = phase.FT / 'sg2_1223/runs/smolvla_1223_s1/checkpoints/008000/pretrained_model'
config = PreTrainedConfig.from_pretrained(str(BASE))
config.device = 'cpu'
pre, _ = make_pre_post_processors(config, pretrained_path=str(BASE),
                                  preprocessor_overrides={'device_processor': {'device': 'cpu'}})
tokens = {}
for task in sorted(set(tasks)):
    sample = recorded['start']
    batch = {k: v.unsqueeze(0) for k, v in sample.items() if k.startswith('observation.')}
    batch['observation.state'] = batch['observation.state'].reshape(1, -1)
    batch['task'] = [task]
    done = pre(batch)
    used = done['observation.language.tokens'][0][done['observation.language.attention_mask'][0].bool()]
    tokens[task] = tuple(used.tolist())
    print('tokens %-42s %d, not truncated: %s' % (task, len(used), len(used) < config.tokenizer_max_length))
assert len(set(tokens.values())) == 3, 'the three representations do not tokenise differently'
print('frames per phase', record['frames_per_phase'])
