"""Tables of the grasp-error study from preds.npz and meta.json (CPU only). Positions are cm in arm_base_link (x fwd, y left, z up)."""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, __import__('os').path.expandvars('$FT_ROOT/analysis'))

import numpy as np
from fk_sg2 import tip_cm

HERE = Path(__file__).resolve().parent
meta = json.loads((HERE / 'meta.json').read_text())
asks, facts = meta['asks'], meta['facts']
preds = np.load(HERE / 'preds.npz')
GROUPS = dict(real=('real_s1', 'real_s2'), co80=('co80_s1', 'co80_s2'))
LEADS = (49, 30, 15, 0)
index = {(a['key'], a['lead'], a['edit']): i for i, a in enumerate(asks)}
target = {k: tip_cm('l', f['action_grasp']) for k, f in facts.items()}
keys = {(s, d): [k for k, f in facts.items() if f['split'] == s and f['day'] == d] for s in ('train', 'held') for d in ('old', 'new')}
norm = lambda v: np.linalg.norm(v, axis=-1)  # noqa: E731

# (samples, draws, 3): predicted hand at the grasp time
tips = {m: np.stack([tip_cm('l', preds[m][i, :, a['lead']]) for i, a in enumerate(asks)]) for m in preds.files}


def mean_tip(model, ks, lead, edit=None):
    return np.array([tips[model][index[k, lead, edit]].mean(0) for k in ks])


def errors(model, ks, lead):
    return mean_tip(model, ks, lead) - np.array([target[k] for k in ks])


print('counts', {k: len(v) for k, v in keys.items()})
everything = np.array(list(target.values()))
print('grasp tip mean %s std %s' % (everything.mean(0).round(1), everything.std(0).round(1)))

print('\n== lead 49: error | signed bias xyz | scatter around bias | draw spread | along approach (neg = short) | per seed')
for g, ms in GROUPS.items():
    for (split, day), ks in keys.items():
        e = [errors(m, ks, 49) for m in ms]
        err = [norm(x).mean() for x in e]
        bias = np.mean([x.mean(0) for x in e], axis=0)
        scatter = np.mean([np.sqrt(((x - x.mean(0)) ** 2).sum(1).mean()) for x in e])
        spread = np.mean([[norm(tips[m][index[k, 49, None]] - tips[m][index[k, 49, None]].mean(0)).mean() for k in ks] for m in ms])
        each = np.mean([[norm(tips[m][index[k, 49, None]] - target[k]).mean() for k in ks] for m in ms])
        # approach direction: recorded hand position 15 frames before the grasp -> at the grasp
        direction = np.array([tip_cm('l', facts[k]['state_grasp']) - tip_cm('l', facts[k]['state']['15']) for k in ks])
        direction /= norm(direction)[:, None]
        along = np.mean([(x * direction).sum(1) for x in e])
        across = np.mean([norm(x - (x * direction).sum(1)[:, None] * direction) for x in e])
        # both seeds averaged: the part of the error the seeds share
        shared = norm(np.mean(e, axis=0)).mean()
        print('%-5s %-5s %-3s err %.2f med %.2f | bias %s |%.1f| | rms-axis-bias %s | scatter %.2f | draws %.2f single-draw err %.2f | along %+.2f across %.2f | seeds %s ensemble %.2f' % (
            g, split, day, np.mean(err), np.median(np.mean([norm(x) for x in e], 0)), bias.round(1), norm(bias),
            np.mean([np.abs(x).mean(0) for x in e], axis=0).round(1), scatter, spread, each, along, across, np.round(err, 2), shared))

print('\n== error by lead (cm), and the hold-still baseline (hand now vs grasp target)')
for (split, day), ks in keys.items():
    hold = [norm(np.array([tip_cm('l', facts[k]['state'][str(l)]) - target[k] for k in ks])).mean() for l in LEADS]
    lag = norm(np.array([tip_cm('l', facts[k]['state_grasp']) - target[k] for k in ks])).mean()
    print('%-5s %-3s hold %s | state vs action at grasp %.2f' % (split, day, np.round(hold, 1), lag))
    for g, ms in GROUPS.items():
        row = [np.mean([norm(errors(m, ks, l)).mean() for m in ms]) for l in LEADS]
        bias = [np.mean([errors(m, ks, l).mean(0) for m in ms], axis=0).round(1).tolist() for l in LEADS]
        print('   %-5s %s bias %s' % (g, np.round(row, 2), bias))

print('\n== demonstrator: recorded grasp position explained by the bottle pixel position')


def design(ks, degree):
    xy = (np.array([facts[k]['blob'] for k in ks]) - [424, 240]) / 100
    cols = [np.ones(len(xy)), xy[:, 0], xy[:, 1]]
    if degree == 2:
        cols += [xy[:, 0] ** 2, xy[:, 1] ** 2, xy[:, 0] * xy[:, 1]]
    return np.stack(cols, 1)


fit, jacobian = {}, {}
for day in ('old', 'new'):
    tr, he = keys['train', day], keys['held', day]
    both = tr + he
    y = np.array([target[k] for k in both])
    px = np.array([facts[k]['blob'] for k in both])
    print(day, 'bottle px std', px.std(0).round(0), 'grasp tip std', y.std(0).round(1))
    for degree in (1, 2):
        x = design(both, degree)
        hat = x @ np.linalg.pinv(x)
        loo = (y - hat @ y) / (1 - np.diag(hat))[:, None]
        coef = np.linalg.lstsq(design(tr, degree), np.array([target[k] for k in tr]), rcond=None)[0]
        he_err = design(he, degree) @ coef - np.array([target[k] for k in he])
        fit[day, degree] = dict(zip(he, he_err))
        print('  degree %d: leave-one-out mean %.2f median %.2f cm (xyz abs %s) | train fit on held %.2f cm, bias %s' % (
            degree, norm(loo).mean(), np.median(norm(loo)), np.abs(loo).mean(0).round(1), norm(he_err).mean(), he_err.mean(0).round(1)))
    jacobian[day] = np.linalg.lstsq(design(both, 1), y, rcond=None)[0][1:] / 100        # (2 px axes, 3 cm axes)
    print('  cm per px: along image x %s, along image y %s' % (jacobian[day][0].round(3), jacobian[day][1].round(3)))
    d = norm(px[:, None] - px[None])
    for limit in (15, 30):
        i, j = np.nonzero(np.triu(d < limit, 1))
        if len(i):
            diff = y[i] - y[j]
            # expected difference from the bottle offset itself is removed
            rest = diff - (px[i] - px[j]) @ jacobian[day]
            print('  pairs < %d px: n=%d, grasp positions differ %.2f cm, after removing the offset %.2f cm (per episode ~ /1.41 = %.2f)' % (
                limit, len(i), norm(diff).mean(), norm(rest).mean(), norm(rest).mean() / 2 ** 0.5))

print('\n== held error vs distance to the nearest training bottle of the same day (px)')
for day in ('old', 'new'):
    he = keys['held', day]
    near = [min(np.hypot(*np.subtract(facts[k]['blob'], facts[t]['blob'])) for t in keys['train', day]) for k in he]
    print(day, 'nearest px', np.round(near).astype(int).tolist())
    for g, ms in GROUPS.items():
        e = np.mean([norm(errors(m, he, 49)) for m in ms], axis=0)
        print('   %-5s err %s' % (g, e.round(1).tolist()))
    print('   fit   err %s' % [round(float(norm(fit[day, 2][k])), 1) for k in he])
all_held = keys['held', 'old'] + keys['held', 'new']
near = np.array([min(np.hypot(*np.subtract(facts[k]['blob'], facts[t]['blob'])) for t in keys['train', facts[k]['day']]) for k in all_held])
for g, ms in GROUPS.items():
    e = np.mean([norm(errors(m, all_held, 49)) for m in ms], axis=0)
    order = np.argsort(near)
    print('   %-5s corr %.2f | 7 nearest %.2f cm (%.0f px) 7 farthest %.2f cm (%.0f px)' % (
        g, np.corrcoef(near, e)[0, 1], e[order[:7]].mean(), near[order[:7]].mean(), e[order[7:]].mean(), near[order[7:]].mean()))

print('\n== follow slope: (pred - train mean) on (true - train mean), per axis, lead 49 (1 = full follow)')
mean_train = np.mean([target[k] for (s, _), ks in keys.items() if s == 'train' for k in ks], axis=0)
for g, ms in GROUPS.items():
    for split in ('train', 'held'):
        ks = keys[split, 'old'] + keys[split, 'new']
        truth = np.array([target[k] for k in ks]) - mean_train
        pred = np.mean([mean_tip(m, ks, 49) for m in ms], axis=0) - mean_train
        slope = [np.polyfit(truth[:, a], pred[:, a], 1)[0] for a in range(3)]
        print('%-5s %-5s slope xyz %s' % (g, split, np.round(slope, 2)))

print('\n== image edit, held-out, lead 49: follow = predicted shift projected on the expected shift')
for g, ms in GROUPS.items():
    for day in ('old', 'new'):
        ks = [k for k in keys['held', day] if (k, 49, 'same') in index]
        artefact = np.mean([norm(mean_tip(m, ks, 49, 'same') - mean_tip(m, ks, 49)).mean() for m in ms])
        removed = np.mean([norm(mean_tip(m, ks, 49, 'removed') - mean_tip(m, ks, 49)).mean() for m in ms])
        line = '%-5s %-3s same-place paste moves %.2f cm, bottle removed %.2f cm' % (g, day, artefact, removed)
        for name, shift in (('left', (-60, 0)), ('right', (60, 0)), ('up', (0, -40)), ('down', (0, 40))):
            expected = np.array(shift) @ jacobian[day]
            moved = np.mean([mean_tip(m, ks, 49, name) - mean_tip(m, ks, 49, 'same') for m in ms], axis=0)
            follow = moved @ expected / (expected @ expected)
            line += ' | %s should %.1f cm, follow %.2f (sd %.2f)' % (name, norm(expected), follow.mean(), follow.std())
        print(line)

# per-episode rows for the record
rows = {k: dict(split=f['split'], day=f['day'], blob=f['blob'], target=target[k].tolist(),
                pred={m: {str(l): mean_tip(m, [k], l)[0].tolist() for l in LEADS} for m in preds.files}) for k, f in facts.items()}
(HERE / 'per_episode.json').write_text(json.dumps(rows))
