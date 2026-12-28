"""M3 early in the reach (lerobot05 python, CPU): the hand 49 steps ahead, asked 100 frames before the grasp, with the
bottle moved. The share followed is relative to what the demos' own commands show at the same moment.
"""
import json

import numpy as np
import predict as P
from fk_sg2 import tip_cm

HERE = P.HERE
places = json.loads((HERE / 'places.json').read_text())
states = json.loads((HERE / 'm3b.json').read_text())
sim = np.load(HERE / 'sim_m3b.npz')
n_in, xy = len(places['inside']), np.array(places['inside'] + places['outside'])
norm = lambda v: np.linalg.norm(v, axis=-1)  # noqa: E731

maps = {}
for day in places['days']:
    names = [n for n in places['real_train'] if P.META[n]['day'] == day and P.META[n]['grasp'] >= 100]
    x = np.c_[[places['real_train'][n] for n in names], np.ones(len(names))] * [100, 100, 1]
    y = np.stack([tip_cm('l', P.E[n + '/action'][P.META[n]['grasp'] - 51, :7])[:2] for n in names])
    maps[day] = np.linalg.lstsq(x, y, rcond=None)[0].T
    print('demos %s n=%d map at this moment %s residual %.2f cm' % (day, len(names), np.round(maps[day][:, :2], 2).tolist(),
                                                                 norm(y - x @ maps[day].T).mean()))

preds = {}
for model in P.MODELS:
    policy, pre, post = P.load(model)
    noise = P.noise_for(policy)
    for day in places['days']:
        for i in range(len(xy)):
            images = {c: sim['%s/%d/%s' % (day, i, c)] for c in P.CAMS}
            preds['%s|%s/%d' % (model, day, i)] = P.run(policy, pre, post, images, states[day], noise).astype(np.float32)
    np.savez(HERE / 'preds_m3b.npz', **preds)
    del policy
    for name, sel in (('inside', slice(0, n_in)), ('outside', slice(n_in, None))):
        follow, err = [], []
        for day in places['days']:
            pred = np.stack([tip_cm('l', preds['%s|%s/%d' % (model, day, i)][:, 49]).mean(0)[:2] for i in range(len(xy))])
            truth = np.c_[xy * 100, np.ones(len(xy))] @ maps[day].T
            dp, dt = pred - pred[:n_in].mean(0), truth - truth[:n_in].mean(0)
            follow.append((dp[sel] * dt[sel]).sum() / (dt[sel] ** 2).sum())
            err.append(norm(pred - truth)[sel].mean())
        print('%-4s %-7s follow %.2f (days %s) err to the demo map %.2f cm' % (model, name, np.mean(follow), np.round(follow, 2),
                                                                              np.mean(err)), flush=True)
