"""Two parts of the real image pasted into the sim one together (all six pairs); same moments, models, seeds and draws as hybrid.py.

All four parts cover the whole image, so pasting all of them is the real image and is only checked here, not predicted.
writes preds_pairs.npz (resumes), pairs_share.json (share of sim pixels left per variant). CPU only.
"""
import itertools
import json
import os
import time

os.environ.pop('CAUSAL_DEVICE', None)  # predict.py then stays on the CPU

import numpy as np
import predict as P
import torch
from hybrid_images import E, PARTS, part_masks, paste, sim

HERE = P.HERE
DRAWS = 4
RAM_STOP_GB = 16
SEEDS = {
    2: dict(real='runs/smolvla_1223_s2', e0='plan/runs/smolvla_e0_base_s2', e6='plan/runs/smolvla_e6_more_realbase_s2'),
    1: dict(real='runs/smolvla_1223_s1', e0='plan/runs/smolvla_e0_base_s1', e6='plan/runs/smolvla_e6_more_realbase_s1'),
}
PAIRS = list(itertools.combinations(PARTS, 2))
torch.set_num_threads(8)


def available_gb():
    for line in open('/proc/meminfo'):
        if line.startswith('MemAvailable'):
            return int(line.split()[1]) / 1e6


def build():
    asks, share, worst = [], {}, 0
    for name, m in P.META.items():
        if m['split'] != 'held':
            continue
        for lead in (49, 100):
            if '%s/%d/head' % (name, lead) not in E:
                continue
            images = {a + '+' + b: {} for a, b in PAIRS}
            for cam in ('head', 'wrist_l', 'wrist_r'):
                key = '%s/%d/%s' % (name, lead, cam)
                real, fake = E[key], sim['m1/' + key]
                parts = part_masks(name, lead, cam)
                everything = np.logical_or.reduce(list(parts.values()))
                worst = max(worst, int(np.abs(paste(fake, real, everything).astype(int) - real).max()))
                for part, mask in parts.items():
                    share.setdefault('fix_' + part + '/' + cam, []).append(float(1 - mask.mean()))
                for a, b in PAIRS:
                    mask = parts[a] | parts[b]
                    images[a + '+' + b][cam] = paste(fake, real, mask)
                    share.setdefault(a + '+' + b + '/' + cam, []).append(float(1 - mask.mean()))
                for part, mask in parts.items():  # triples; seed 2 of these is already in preds_hybrid.npz
                    images.setdefault('break_' + part, {})[cam] = paste(real, fake, mask)
            state = P.E[name + '/state'][m['grasp'] - lead]
            asks += [('%s/%d/%s' % (name, lead, v), img, state) for v, img in images.items()]
    print('all four parts pasted vs real image, largest pixel difference:', worst, flush=True)
    (HERE / 'pairs_share.json').write_text(json.dumps({k: float(np.mean(v)) for k, v in share.items()}, indent=1))
    return asks


def main():
    asks = build()
    print(len(asks), 'asks per model', flush=True)
    path = HERE / 'preds_pairs.npz'
    out = dict(np.load(path)) if path.exists() else {}
    for seed, models in SEEDS.items():
        P.MODELS = models
        for model in models:
            todo = [a for a in asks if seed == 1 or not a[0].rsplit('/', 1)[1].startswith('break_')]
            todo = [a for a in todo if '%d/%s/%s' % (seed, model, a[0]) not in out]
            if not todo:
                continue
            policy, pre, post = P.load(model)
            noise = P.noise_for(policy)[:DRAWS]
            for i, (key, images, state) in enumerate(todo):
                if available_gb() < RAM_STOP_GB:
                    np.savez(path, **out)
                    raise SystemExit('stopped: RAM available %.1f GB' % available_gb())
                if i % 20 == 0:
                    print(seed, model, i, len(todo), time.strftime('%T'), flush=True)
                    np.savez(path, **out)
                out['%d/%s/%s' % (seed, model, key)] = P.run(policy, pre, post, images, state, noise)[:, 49].astype(np.float32)
            np.savez(path, **out)
            print(seed, model, 'done', flush=True)
            del policy


main()
