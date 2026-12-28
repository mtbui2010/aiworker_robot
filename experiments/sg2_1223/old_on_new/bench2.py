"""Does float32 make the CPU chunk faster, and does it give the same actions? usage: bench2.py"""
import collections
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
import torch

import eval_old as O
from lerobot.datasets.lerobot_dataset import LeRobotDataset

torch.set_num_threads(3)
path = str(O.E.FT / 'runs/sd_smolvla/checkpoints/003000/pretrained_model')
data = LeRobotDataset('local/held', root=O.E.HELD, video_backend='pyav', delta_timestamps={'action': [0.0]})
sample = data[50]
policy = O.load_cpu(path)
pre, post = O.make_pre_post_processors(policy.config, pretrained_path=path,
                                       preprocessor_overrides={'device_processor': {'device': 'cpu'}})
print('dtypes', collections.Counter(str(p.dtype) for p in policy.parameters()), torch.backends.cpu.get_cpu_capability())
out = {}
for label in ('loaded', 'float32'):
    if label == 'float32':
        policy.float()
    start = time.time()
    try:
        out[label] = O.P.chunk(policy, pre, post, sample)
    except RuntimeError as error:
        print(label, 'failed', error)
        continue
    print('%s chunk %.1f s' % (label, time.time() - start), flush=True)
if len(out) == 2:
    print('max action difference rad %.4f mean %.5f' % (np.abs(out['loaded'] - out['float32']).max(),
                                                   np.abs(out['loaded'] - out['float32']).mean()))
