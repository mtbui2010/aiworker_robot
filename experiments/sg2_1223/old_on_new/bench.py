"""Time the parts of one SmolVLA CPU chunk for a few thread counts. usage: bench.py"""
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import torch

import eval_old as O
from lerobot.datasets.lerobot_dataset import LeRobotDataset

path = str(O.E.FT / 'runs/sd_smolvla/checkpoints/003000/pretrained_model')
data = LeRobotDataset('local/held', root=O.E.HELD, video_backend='pyav', delta_timestamps={'action': [0.0]})
policy = O.load_cpu(path)
pre, post = O.make_pre_post_processors(policy.config, pretrained_path=path,
                                       preprocessor_overrides={'device_processor': {'device': 'cpu'}})
model = policy.model
original = model.embed_prefix


def timed(*args, **kwargs):
    start = time.time()
    out = original(*args, **kwargs)
    print('  prefix %.1f s' % (time.time() - start), flush=True)
    return out


model.embed_prefix = timed
for threads in (6, 3):
    torch.set_num_threads(threads)
    start = time.time()
    sample = data[50]
    print('decode %.1f s' % (time.time() - start))
    start = time.time()
    O.P.chunk(policy, pre, post, sample)
    print('threads %d chunk %.1f s' % (threads, time.time() - start), flush=True)
