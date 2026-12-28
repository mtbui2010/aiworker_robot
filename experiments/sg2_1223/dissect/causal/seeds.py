"""M2 and M3 tables for seed 2 and seed 1 side by side (numpy only). writes seeds.json"""
import json

import numpy as np

import analyze_lib as A

HERE = A.HERE
rng = np.random.default_rng(0)
norm = lambda v: np.linalg.norm(v, axis=-1)  # noqa: E731
places = json.loads((HERE / 'places.json').read_text())
info = json.loads((HERE / 'sim_ctrl.json').read_text())
ctrl = np.load(HERE / 'sim_ctrl.npz')
n_in, xy = len(places['inside']), np.array(places['inside'] + places['outside'])
train = [n for n, m in A.META.items() if m['split'] == 'train' and m['grasp'] is not None and m['grasp'] >= 49]


def ci(d):
    d = np.asarray(d)
    means = d[rng.integers(len(d), size=(4000, len(d)))].mean(1)
    return '%+.2f [%+.2f, %+.2f]' % (d.mean(), *np.percentile(means, [2.5, 97.5]))


def ridge(x, y, query):
    x_mean, y_mean, n = x.mean(0), y.mean(0), len(x)
    xc, yc = (x - x_mean).astype(np.float64), y - y_mean
    gram = xc @ xc.T
    best = None
    for lam in (1e-4, 1e-3, 1e-2, 1e-1, 1.0, 10.0):
        inverse = np.linalg.inv(gram + lam * np.trace(gram) / n * np.eye(n))
        hat = gram @ inverse
        loo = (((yc - hat @ yc) / np.clip(1 - np.diag(hat) - 1 / n, 1e-6, None)[:, None]) ** 2).mean()
        if best is None or loo < best[0]:
            best = (loo, inverse @ yc)
    return y_mean + (query - x_mean) @ xc.T @ best[1]


def tip(chunks):
    return A.tip_cm('l', chunks[:, 49]).mean(0)


def load(seed, model):
    """(predictions by key, expert states / chunks by key) of one model."""
    if seed == 1:
        return dict(np.load(HERE / ('preds_s1_%s.npz' % model))), dict(np.load(HERE / ('feats_s1_%s.npz' % model)))
    preds = {}
    for file in ('preds_m13.npz', 'preds_ctrl.npz'):
        preds.update({k.split('|', 1)[1]: v for k, v in np.load(HERE / file).items() if k.startswith(model + '|')})
    early = np.load(HERE / 'preds_m3b.npz')
    preds.update({'m3b/' + k.split('|', 1)[1]: v for k, v in early.items() if k.startswith(model + '|')})
    all_feats = np.load(HERE / 'feats.npz')
    feats = {k.split('|', 1)[1]: all_feats[k] for k in all_feats.files if k.startswith(model + '|')}
    return preds, feats


def demo_maps(lead_from_grasp, min_grasp):
    maps = {}
    for day in places['days']:
        names = [n for n in places['real_train'] if A.META[n]['day'] == day and A.META[n]['grasp'] >= min_grasp]
        x = np.c_[[places['real_train'][n] for n in names], np.ones(len(names))] * [100, 100, 1]
        y = np.stack([A.target(n, A.META[n]['grasp'] - lead_from_grasp)[:2] for n in names])
        maps[day] = np.linalg.lstsq(x, y, rcond=None)[0].T
    return maps


def follow_places(preds, pattern, maps):
    inside, outside = [], []
    for day in places['days']:
        pred = np.stack([tip(preds[pattern % (day, i)])[:2] for i in range(len(xy))])
        truth = np.c_[xy * 100, np.ones(len(xy))] @ maps[day].T
        dp, dt = pred - pred[:n_in].mean(0), truth - truth[:n_in].mean(0)
        for out, sel in ((inside, slice(0, n_in)), (outside, slice(n_in, None))):
            out.append((dp[sel] * dt[sel]).sum() / (dt[sel] ** 2).sum())
    return float(np.mean(inside)), float(np.mean(outside))


def slope(pred, truth, groups):
    pred, truth = pred[:, :2].copy(), truth[:, :2].copy()
    for g in set(groups):
        sel = np.array(groups) == g
        pred[sel] -= pred[sel].mean(0)
        truth[sel] -= truth[sel].mean(0)
    return float((pred * truth).sum() / (truth ** 2).sum())


hand = {s: np.stack([A.target(n, A.META[n]['grasp']) for n in names]) for s, names in (('train', train), ('held', A.HELD))}
at_grasp, early_maps = demo_maps(0, 49), demo_maps(51, 100)
result, errors = {}, {}
for seed in (2, 1):
    for model in A.MODELS:
        preds, feats = load(seed, model)
        row = {}
        for moment in ('first', 'g49'):
            x = {s: np.stack([feats['%s/%s|expert' % (n, moment)][[0, 12, 24, 36, 49]].ravel() for n in names]).astype(np.float32)
                 for s, names in (('train', train), ('held', A.HELD))}
            probe = norm(ridge(x['train'], hand['train'], x['held']) - hand['held'])
            row['probe_' + moment] = float(probe.mean())
        out = {s: norm(np.stack([A.tip_cm('l', feats['%s/g49|chunk' % n][49]) for n in names]) - hand[s])
               for s, names in (('train', train), ('held', A.HELD))}
        row['output_held'], row['output_train'] = float(out['held'].mean()), float(out['train'].mean())
        row['output_minus_probe'] = ci(out['held'] - probe)
        errors[seed, model] = (out['held'], probe)
        for cond in ('armstate', 'meanstate'):
            row['m3_' + cond] = follow_places(preds, 'm3/%%s/%%d/%s' % cond, at_grasp)
        row['m3b'] = follow_places(preds, 'm3b/%s/%d', early_maps)
        truth = np.stack([A.tip_cm('l', ctrl[k + '/action'][m['grasp'], :7]) for k, m in info.items()])
        days = [m['day'] for m in info.values()]
        for kind, cond in (('train', 'own'), ('clean', 'own'), ('clean', 'dayarm'), ('clean', 'meanstate')):
            pred = np.stack([tip(preds['ctl/%s/%s/%s' % (k, kind, cond)]) for k in info])
            row['ctl_%s_%s' % (kind, cond)] = (float(norm(pred - truth).mean()), slope(pred, truth, days))
        days = [A.META[n]['day'] for n in A.HELD]
        for kind in ('real', 'sim'):
            for cond in ('dayarm', 'meanstate'):
                pred = np.stack([tip(preds['held/%s/%s/%s' % (n, kind, cond)]) for n in A.HELD])
                row['held_%s_%s' % (kind, cond)] = (float(norm(pred - hand['held']).mean()), slope(pred, hand['held'], days))
        result['s%d %s' % (seed, model)] = row
        print('s%d %-4s %s' % (seed, model, json.dumps(row, default=float)))
for model in ('e0', 'e6'):
    for seed in (2, 1):
        print('s%d %s output-probe gap minus that of real: %s' % (
            seed, model, ci((errors[seed, model][0] - errors[seed, model][1]) - (errors[seed, 'real'][0] - errors[seed, 'real'][1]))))
(HERE / 'seeds.json').write_text(json.dumps(result, default=float))
