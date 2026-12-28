"""Predicted left hand (chunk step 49) on the real/sim hybrids, three models, seeds 2 and 1. CPU only, 4 noise draws.

The same draws go to every variant of one model. Seed 1 gets the sim image and the fixes only (no break / seam variants).
writes preds_hybrid.npz (resumes when it exists).
"""
import subprocess
import time

import numpy as np
import predict as P
import torch
from hybrid_images import variants

HERE = P.HERE
DRAWS = 4
LEAN = ('real', 'sim', 'fix_bottle', 'fix_arm', 'fix_box', 'fix_background', 'colour_all')  # seed 1
torch.set_num_threads(4)
GPU_STOP_MIB = 18000
RAM_STOP_GB = 11  # the training guard stops training below 5 GB; this process takes about 4
SEEDS = {
    2: dict(real='runs/smolvla_1223_s2', e0='plan/runs/smolvla_e0_base_s2', e6='plan/runs/smolvla_e6_more_realbase_s2'),
    1: dict(real='runs/smolvla_1223_s1', e0='plan/runs/smolvla_e0_base_s1', e6='plan/runs/smolvla_e6_more_realbase_s1'),
}


def available_gb():
    for line in open('/proc/meminfo'):
        if line.startswith('MemAvailable'):
            return int(line.split()[1]) / 1e6


def gpu_used():
    return int(subprocess.check_output(['nvidia-smi', '--query-gpu=memory.used', '--format=csv,noheader,nounits']).split()[0])


def main():
    if P.DEVICE == 'cuda':  # a hard cap of 2.8 GB for this process (plus the CUDA context)
        torch.cuda.set_per_process_memory_fraction(2.8e9 / torch.cuda.get_device_properties(0).total_memory)
    asks = []
    for name, m in P.META.items():
        if m['split'] != 'held':
            continue
        for lead in (49, 100):
            if '%s/%d/head' % (name, lead) in P.E:
                state = P.E[name + '/state'][m['grasp'] - lead]
                asks += [('%s/%d/%s' % (name, lead, v), images, state) for v, images in variants(name, lead).items()]
    print(len(asks), 'asks per model', flush=True)
    path = HERE / 'preds_hybrid.npz'
    out = dict(np.load(path)) if path.exists() else {}
    for seed, models in SEEDS.items():
        P.MODELS = models
        for model in models:
            todo = [a for a in asks if seed == 2 or a[0].rsplit('/', 1)[1] in LEAN]
            todo = [a for a in todo if '%d/%s/%s' % (seed, model, a[0]) not in out]
            if not todo:
                continue
            policy, pre, post = P.load(model)
            noise = P.noise_for(policy)[:DRAWS]
            for i, (key, images, state) in enumerate(todo):
                if i % 5 == 0 and (available_gb() < RAM_STOP_GB or gpu_used() > GPU_STOP_MIB):  # leave room to the training
                    np.savez(path, **out)
                    raise SystemExit('stopped: GPU total %d MiB, RAM available %.0f GB' % (gpu_used(), available_gb()))
                if i % 20 == 0:
                    print(seed, model, i, len(todo), time.strftime('%T'), flush=True)
                    np.savez(path, **out)
                out['%d/%s/%s' % (seed, model, key)] = P.run(policy, pre, post, images, state, noise)[:, 49].astype(np.float32)
            np.savez(path, **out)
            print(seed, model, 'done', flush=True)
            del policy
            if P.DEVICE == 'cuda':
                print('peak GPU %.2f GB' % (torch.cuda.max_memory_reserved() / 1e9), flush=True)
                P.CACHE.clear()
                torch.cuda.empty_cache()


main()
