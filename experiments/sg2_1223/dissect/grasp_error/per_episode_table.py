"""Held-out rows at lead 49, the outlier check and the paired policy-minus-pixel-fit difference (CPU, reads the json files)."""
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
data = json.loads((HERE / 'per_episode.json').read_text())
train = [r for r in data.values() if r['split'] == 'train']
held = {k: r for k, r in data.items() if r['split'] == 'held'}


def features(rows):
    xy = (np.array([r['blob'] for r in rows]) - [424, 240]) / 100
    return np.stack([np.ones(len(xy)), xy[:, 0], xy[:, 1], xy[:, 0] ** 2, xy[:, 1] ** 2, xy[:, 0] * xy[:, 1]], 1)


fit = {}
for day in ('old', 'new'):
    rows = [r for r in train if r['day'] == day]
    coef = np.linalg.lstsq(features(rows), np.array([r['target'] for r in rows]), rcond=None)[0]
    for k, r in held.items():
        if r['day'] == day:
            fit[k] = float(np.linalg.norm(features([r])[0] @ coef - r['target']))

error = {}
for k, r in held.items():
    error[k] = {}
    text = []
    for g in ('real', 'co80'):
        each = [np.array(r['pred']['%s_s%d' % (g, s)]['49']) - r['target'] for s in (1, 2)]
        error[k][g] = float(np.mean([np.linalg.norm(x) for x in each]))
        text.append('%s %.1f %s' % (g, error[k][g], np.mean(each, 0).round(1)))
    print(k, r['day'], np.round(r['blob']), 'target', np.round(r['target'], 1), *text, 'fit %.1f' % fit[k])

rng = np.random.default_rng(0)
for g in ('real', 'co80'):
    for name, keep in (('old', [k for k in held if held[k]['day'] == 'old']), ('new', [k for k in held if held[k]['day'] == 'new']),
                       ('all', list(held)), ('all without held11', [k for k in held if k != 'held11'])):
        diff = np.array([error[k][g] - fit[k] for k in keep])
        boot = diff[rng.integers(0, len(diff), (5000, len(diff)))].mean(1)
        print('%-4s %-18s n=%d policy %.2f fit %.2f diff %+.2f (95%% %+.2f..%+.2f)' % (
            g, name, len(keep), np.mean([error[k][g] for k in keep]), np.mean([fit[k] for k in keep]), diff.mean(),
            *np.percentile(boot, [2.5, 97.5])))
