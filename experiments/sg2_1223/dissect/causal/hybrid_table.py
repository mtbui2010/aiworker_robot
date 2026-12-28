"""Tables of the hybrid test: hand distance (cm) from the prediction on the real images; total, height, horizontal."""
import numpy as np

from analyze_lib import HELD, HERE, tip_cm

preds = np.load(HERE / 'preds_hybrid.npz')
rng = np.random.default_rng(0)
VARIANTS = ('sim', 'fix_bottle', 'fix_arm', 'fix_box', 'fix_background', 'colour_all', 'break_bottle', 'break_arm', 'break_box',
            'break_background', 'seam_bottle', 'seam_arm', 'seam_background')


def ci(values):
    values = np.asarray(values)
    means = values[rng.integers(len(values), size=(4000, len(values)))].mean(1)
    return '[%+.1f, %+.1f]' % tuple(np.percentile(means, [2.5, 97.5]))


for lead in (49, 100):
    names = [n for n in HELD if '2/real/%s/%d/real' % (n, lead) in preds]
    print('\n== lead %d, n=%d held-out moments; each cell: total / height / horizontal cm' % (lead, len(names)))
    removed = {v: [] for v in VARIANTS}
    for model in ('real', 'e0', 'e6'):
        for seed in (2, 1):
            tips = {v: np.stack([tip_cm('l', preds['%d/%s/%s/%d/%s' % (seed, model, n, lead, v)]).mean(0) for n in names])
                    for v in ('real',) + VARIANTS if '%d/%s/%s/%d/%s' % (seed, model, names[0], lead, v) in preds}
            text = []
            for v in VARIANTS:
                if v not in tips:
                    continue
                d = tips[v] - tips['real']
                text.append('%s %.1f/%.1f/%.1f' % (v, np.linalg.norm(d, axis=1).mean(), np.abs(d[:, 2]).mean(),
                                                   np.linalg.norm(d[:, :2], axis=1).mean()))
                removed[v].append(np.linalg.norm(tips['sim'] - tips['real'], axis=1) - np.linalg.norm(d, axis=1))
            print('%-4s s%d  %s' % (model, seed, ' | '.join(text)))
    print('removed from the sim difference (cm, mean over seeds; 95% range over episodes), by model:')
    for v in VARIANTS[1:6]:
        row = []
        for k, model in enumerate(('real', 'e0', 'e6')):
            per_episode = np.mean(removed[v][2 * k:2 * k + 2], axis=0)
            row.append('%s %+.1f %s' % (model, per_episode.mean(), ci(per_episode)))
        print('  %-15s %s' % (v, ' | '.join(row)))
