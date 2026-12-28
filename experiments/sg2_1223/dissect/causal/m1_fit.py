"""M1 before and after the candidate mounts, seeds 2 and 1: hand difference (cm, chunk step 49) real against sim images.

usage: CAUSAL_DEVICE=cpu|cuda m1_fit.py    writes preds_m1_fit.npz
"""
import json

import early  # noqa: F401  (import guard below)
import numpy as np
import predict as P
import torch
from fk_sg2 import tip_cm

HERE = P.HERE
SEEDS = {
    2: dict(real='runs/smolvla_1223_s2', e0='plan/runs/smolvla_e0_base_s2', e6='plan/runs/smolvla_e6_more_realbase_s2'),
    1: dict(real='runs/smolvla_1223_s1', e0='plan/runs/smolvla_e0_base_s1', e6='plan/runs/smolvla_e6_more_realbase_s1'),
}
sims = dict(before=np.load(HERE / 'sim.npz'), after=np.load(HERE / 'sim_fit.npz'))
held = [n for n, m in P.META.items() if m['split'] == 'held']
old = dict(np.load(HERE / 'preds_m13.npz'))  # seed 2: real and before (sim) already asked, on the CPU


def asks():
    for name in held:
        m = P.META[name]
        for lead in (49, 75, 100):
            if '%s/%d/head' % (name, lead) not in P.E:
                continue
            state = P.E[name + '/state'][m['grasp'] - lead]
            yield name, lead, 'real', {c: P.E['%s/%d/%s' % (name, lead, c)] for c in P.CAMS}, state
            for kind, sim in sims.items():
                yield name, lead, kind, {c: sim['m1/%s/%d/%s' % (name, lead, c)] for c in P.CAMS}, state


if P.DEVICE == 'cuda':
    assert early.gpu_is_free(), 'the GPU is wanted by training'
    torch.cuda.set_per_process_memory_fraction(3.2e9 / torch.cuda.get_device_properties(0).total_memory)
preds = {}
for seed, models in SEEDS.items():
    P.MODELS = models
    for model in models:
        policy, pre, post = P.load(model)
        noise = P.noise_for(policy)
        for i, (name, lead, kind, images, state) in enumerate(asks()):
            if P.DEVICE == 'cuda' and i % 20 == 0 and not early.gpu_is_free():
                raise SystemExit('stopped: training wants the GPU')
            # every seed-2 number is asked again, so before and after come from the same device
            preds['%d/%s/%s/%d/%s' % (seed, model, name, lead, kind)] = P.run(policy, pre, post, images, state, noise).astype(np.float32)
        print(seed, model, 'done', flush=True)
        np.savez(HERE / 'preds_m1_fit.npz', **preds)
        del policy
        P.CACHE.clear()

print('\nhand difference real vs sim images (cm), before -> after; horizontal / vertical; n episodes')
for seed in SEEDS:
    for model in SEEDS[seed]:
        for lead in (49, 75, 100):
            names = [n for n in held if '%d/%s/%s/%d/real' % (seed, model, n, lead) in preds]
            tips = {k: np.stack([tip_cm('l', preds['%d/%s/%s/%d/%s' % (seed, model, n, lead, k)][:, 49]).mean(0) for n in names])
                    for k in ('real', 'before', 'after')}
            row = []
            for kind in ('before', 'after'):
                d = tips[kind] - tips['real']
                row.append((np.linalg.norm(d, axis=1), np.linalg.norm(d[:, :2], axis=1), np.abs(d[:, 2])))
            change = row[1][0] - row[0][0]
            means = change[np.random.default_rng(0).integers(len(change), size=(4000, len(change)))].mean(1)
            print('s%d %-4s lead %-3d n=%d  %.1f -> %.1f (change %+.1f [%+.1f, %+.1f]) | horizontal %.1f -> %.1f, vertical %.1f -> %.1f' % (
                seed, model, lead, len(names), row[0][0].mean(), row[1][0].mean(), change.mean(), *np.percentile(means, [2.5, 97.5]),
                row[0][1].mean(), row[1][1].mean(), row[0][2].mean(), row[1][2].mean()))
if 'real|m1/%s/49/sim' % held[0] in old:
    cpu = np.mean([np.linalg.norm(tip_cm('l', old['real|m1/%s/49/sim' % n][:, 49]).mean(0)
                                  - tip_cm('l', old['real|m1/%s/49/real' % n][:, 49]).mean(0)) for n in held])
    print('seed 2 real-only lead 49 "before" as first reported (CPU noise): %.1f cm' % cpu)
