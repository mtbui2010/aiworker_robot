"""Single parts, pairs and triples (break_P = the three parts other than P) pasted into the sim image.

Hand distance (cm) from the prediction on the real images: total / height / horizontal; mean over models and seeds.
"""
import itertools
import json

import numpy as np

from analyze_lib import HELD, HERE, MODELS, tip_cm

preds = {**np.load(HERE / 'preds_hybrid.npz'), **np.load(HERE / 'preds_pairs.npz')}
share = json.loads((HERE / 'pairs_share.json').read_text())
PARTS = ('bottle', 'arm', 'box', 'background')
PAIRS = [a + '+' + b for a, b in itertools.combinations(PARTS, 2)]
rng = np.random.default_rng(0)


def tip(seed, model, name, lead, variant):
    return tip_cm('l', preds['%d/%s/%s/%d/%s' % (seed, model, name, lead, variant)]).mean(0)


def sizes(d):
    return np.array([np.linalg.norm(d, axis=-1), np.abs(d[..., 2]), np.linalg.norm(d[..., :2], axis=-1)])


def sim_share(variant):
    """Share of sim pixels, mean over the three cameras."""
    cams = ('head', 'wrist_l', 'wrist_r')
    if variant == 'sim':
        return 1.0
    if variant.startswith('seam_'):
        return float('nan')
    if variant.startswith('break_'):
        return 1 - np.mean([share['fix_%s/%s' % (variant[6:], c)] for c in cams])
    return np.mean([share['%s/%s' % (variant, c)] for c in cams])


for lead in (49, 100):
    names = [n for n in HELD if '2/real/%s/%d/real' % (n, lead) in preds]
    print('\n== lead %d, n=%d moments' % (lead, len(names)))
    for seed_pair_model in MODELS:
        d = np.stack([tip(2, seed_pair_model, n, lead, 'real') - tip(1, seed_pair_model, n, lead, 'real') for n in names])
        print('seed noise on real images (s2 vs s1) %-4s %.1f/%.1f/%.1f' % ((seed_pair_model,) + tuple(sizes(d).mean(1))))
    plain = None
    variants = ['sim'] + ['fix_' + p for p in PARTS] + PAIRS + ['break_' + p for p in PARTS]
    variants += ['seam_bottle', 'seam_arm', 'seam_background']
    for v in variants:
        runs = [(s, m) for s in (2, 1) for m in MODELS if '%d/%s/%s/%d/%s' % (s, m, names[0], lead, v) in preds]
        if not runs:
            continue
        # (runs, 3, episodes)
        got = np.array([sizes(np.stack([tip(s, m, n, lead, v) - tip(s, m, n, lead, 'real') for n in names])) for s, m in runs])
        ep = got.mean(0)
        if v == 'sim':
            plain = ep
        means = ep[0][rng.integers(len(names), size=(4000, len(names)))].mean(1)
        by_model = ' '.join('%s %.1f' % (m, got[[k for k, r in enumerate(runs) if r[1] == m], 0].mean()) for m in MODELS)
        text = '%-18s sim px %3.0f%%  %.1f/%.1f/%.1f  [%.1f, %.1f]  %s  seeds %s' % (
            (v, 100 * sim_share(v)) + tuple(ep.mean(1)) + tuple(np.percentile(means, [2.5, 97.5])) + (by_model,)
            + (''.join(sorted({str(s) for s, _ in runs})),))
        if v != 'sim' and not v.startswith('seam'):
            removed = plain[0] - ep[0]
            boot = removed[rng.integers(len(names), size=(4000, len(names)))].mean(1)
            text += '  removed %+.1f [%+.1f, %+.1f] = %.0f%%' % (
                (removed.mean(),) + tuple(np.percentile(boot, [2.5, 97.5])) + (100 * removed.mean() / plain[0].mean(),))
        print(text)
