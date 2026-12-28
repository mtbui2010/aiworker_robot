"""Summary table (cm, 95% bootstrap over episodes) and the split of the hand error into offset and rest. usage: split.py"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import numpy as np
import pyarrow.parquet as pq

import eval_1223 as E

MODELS = {'smolvla-v5': ['smolvla-v5-s%d' % s for s in (1000, 1001, 1002, 1003)],
          'smolvla-v4v5': ['smolvla-v4v5-s1001', 'smolvla-v4v5-s1002'], 'act-v5': ['act-v5'], 'pi05-v5': ['pi05-v5']}
RNG = np.random.default_rng(0)


def interval(values):
    means = [values[RNG.integers(0, len(values), len(values))].mean() for _ in range(10000)]
    return np.percentile(means, [2.5, 97.5])


def grasp_xyz(info):
    """Left gripper position (cm) at the grasp: the stand-in for where the bottle is, in the arm base frame."""
    return {e: E.tip_cm('l', v['state'][v['grasp'], 0:7]) for e, v in info.items() if v['grasp'] is not None}


def states_of(root):
    table = pq.read_table(sorted((root / 'data').rglob('*.parquet')), columns=['episode_index', 'observation.state'])
    episode, state = table['episode_index'].to_numpy(), np.array(table['observation.state'].to_pylist())
    return {int(e): E.episode_info(state[episode == e], state[episode == e]) for e in np.unique(episode)}


def load(name, suffix=''):
    """All asks of one checkpoint: name.json and the one-ask files name__ask.json merged."""
    merged = None
    for f in [HERE / (name + suffix + '.json'), *sorted(HERE.glob(name + suffix + '__*.json'))]:
        if not f.exists():
            continue
        part = json.loads(f.read_text())
        if merged is None:
            merged = part
        else:
            for key in ('asks', 'tips'):
                merged.setdefault(key, {}).update(part.get(key, {}))
    return merged


def errors(runs, ask):
    """Episode keys, per-seed signed errors (seeds, n, 3) and per-seed distances (seeds, n)."""
    keys = list(runs[0]['tips'][ask])
    signed = np.array([[np.subtract(r['tips'][ask][k]['pred'], r['tips'][ask][k]['target']) for k in keys] for r in runs])
    return keys, signed, np.linalg.norm(signed, axis=2)


def residual_loo(signed):
    """Error left after removing the mean offset of the OTHER episodes, per episode, averaged over seeds."""
    n = signed.shape[1]
    others = (signed.sum(1, keepdims=True) - signed) / (n - 1)
    return np.linalg.norm(signed - others, axis=2).mean(0)


def main():
    infos = {'t': E.load_info(E.TRAIN), 'h': E.load_info(E.HELD)}
    mapping = json.loads((E.FT / 'data_1223/mapping.json').read_text())
    v5_train = [x['new'] for x in mapping['sg2_1223_train'] if x['source'] == 'v5']
    old_tips = grasp_xyz(infos['t'])
    bottles = {'v5': np.array([old_tips[e] for e in v5_train if e in old_tips]),
               'v4v5': np.array(list(grasp_xyz(states_of(E.FT / 'data_all/lerobot/sg2_bin_all')).values()))}
    new_xyz = {k + str(e): v for k in 'th' for e, v in grasp_xyz(infos[k]).items()}
    mine = [v for k, v in new_xyz.items() if k[0] == 'h' and int(k[1:]) >= 8] + [old_tips[x['new']] for x in
            mapping['sg2_1223_train'] if x['raw'].startswith('2026-12-23')]
    for label, pts in [('old v5 train', bottles['v5']), ('12-23 (33)', np.array(mine))]:
        print('grasp point %-13s mean fwd/left/up %s sd %s' % (label, np.round(pts.mean(0), 1), np.round(pts.std(0), 1)))

    for model, names in MODELS.items():
        runs = [r for r in (load(n) for n in names) if r]
        if not runs:
            continue
        print('\n== %s (%d seeds, draws %d)' % (model, len(runs), runs[0]['draws']))
        for ask in ('g49', 'g100', 'h20'):
            if any(ask not in r['asks'] for r in runs):
                continue
            keys = list(runs[0]['asks'][ask])
            cm = np.array([[r['asks'][ask][k] for k in keys] for r in runs]).mean(0)
            six = np.array([v for k, v in zip(keys, cm) if k[0] == 'h'])
            lo, hi = interval(cm)
            print('%-4s n=%d cm %.2f [%.2f, %.2f] | same run on the 6: %.2f' % (ask, len(cm), cm.mean(), lo, hi, six.mean()))
            if ask == 'h20' or any(ask not in r.get('tips', {}) for r in runs):
                continue
            keys, signed, dist = errors(runs, ask)
            vectors = signed.mean(0)                        # (n, 3) mean over seeds
            offset = vectors.mean(0)
            ci = [interval(vectors[:, i]) for i in range(3)]
            rest = residual_loo(signed)
            rlo, rhi = interval(rest)
            train = bottles['v4v5' if model == 'smolvla-v4v5' else 'v5']
            near = np.array([np.linalg.norm(train[:, :2] - new_xyz[k][:2], axis=1).min() for k in keys])
            ranks = lambda x: np.argsort(np.argsort(x))  # noqa: E731
            boot = []
            for _ in range(5000):
                i = RNG.integers(0, len(keys), len(keys))
                boot.append(np.corrcoef(ranks(near[i]), ranks(rest[i]))[0, 1])
            slope = np.polyfit(near, rest, 1)[0]
            print('     offset fwd/left/up %s  CI %s' % (np.round(offset, 1), [np.round(c, 1).tolist() for c in ci]))
            print('     error %.2f -> without offset (leave-one-out) %.2f [%.2f, %.2f]' % (dist.mean(), rest.mean(), rlo, rhi))
            print('     nearest old bottle (xy) median %.1f max %.1f cm; rest vs distance: spearman %.2f [%.2f, %.2f], slope %.2f cm/cm'
                  % (np.median(near), near.max(), np.corrcoef(ranks(near), ranks(rest))[0, 1],
                     *np.percentile(boot, [2.5, 97.5]), slope))
            xyz = np.array([new_xyz[k] for k in keys])
            for axis, label, ends in [(0, 'forward', ('near', 'mid', 'far')), (1, 'left', ('right', 'mid', 'left'))]:
                order = np.argsort(xyz[:, axis])
                thirds = np.array_split(order, 3)
                print('     by %-7s: ' % label + '  '.join('%s (%.0f..%.0f cm) rest %.1f total %.1f' % (
                    e, xyz[t, axis].min(), xyz[t, axis].max(), rest[t].mean(), dist.mean(0)[t].mean()) for e, t in zip(ends, thirds)))

    print('\n== same-day control (8 held-out episodes of 12-18)')
    for name in ['act-v5', 'smolvla-v5-s1000', 'smolvla-v5-s1001', 'smolvla-v4v5-s1001']:
        r = load(name, '-old8')
        if not r:
            continue
        for ask, tips in r.get('tips', {}).items():
            signed = np.array([np.subtract(t['pred'], t['target']) for t in tips.values()])
            print('%-20s %-4s n=%d cm %.2f offset fwd/left/up %s' % (name, ask, len(signed),
                  np.linalg.norm(signed, axis=1).mean(), np.round(signed.mean(0), 1)))


if __name__ == '__main__':
    main()
