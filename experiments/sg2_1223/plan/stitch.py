"""Stitch test: at every asked moment take the absolute or the relative model, as the phase rule of phase.py says.

usage: stitch.py     reads eval/ and plan/stitch/ (per-episode cm) and writes plan/stitch/table.json; also prints the table
Columns: the pure absolute model, the pure relative model, the stitched one (means over seeds then episodes), stitched minus
absolute with a 95 % interval over episodes, and the share of episodes whose asked moment is in each phase.
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import numpy as np  # noqa: E402

import extra_asks as X  # noqa: E402
import phase  # noqa: E402

E = X.E
ASKS = ['g100', 'g80', 'g60', 'g49', 'h20', 'h10'] + list(X.ASKS)
SEEDS = {'old': (1001, 1002, 1003), 'new': (1001, 1002, 1003), 'strip': (1001, 1002)}


def asked(info, name):
    """(frame, side that is scored) or None."""
    if name in X.ASKS:
        found = X.moment(info, name)
        return None if found is None else (found[0], 'l' if name == 'c49l' else 'r')
    anchor = info['grasp'] if name[0] == 'g' else info['right_close']
    lead = int(name[1:])
    return None if anchor is None or anchor - lead < 0 else (anchor - lead, 'l' if name[0] == 'g' else 'r')


def cm(row, seed, group, name):
    """{episode: cm} of one model at one ask."""
    if name in X.ASKS:
        values = json.loads((HERE / 'stitch' / ('%s__%d.json' % (row, seed))).read_text())[group][name]
    else:
        record = json.loads((E.FT / 'sg2_1223/eval' / ('%s__%d__8000.json' % (row, seed))).read_text())
        values = {e: v['cm'] for e, v in record['groups'][group][name]['per_episode'].items()}
    return {int(e): v for e, v in values.items()}


def interval(values):
    values = np.asarray(values)
    means = values[np.random.default_rng(0).integers(len(values), size=(10000, len(values)))].mean(1)
    return [float(values.mean())] + np.percentile(means, [2.5, 97.5]).tolist()


def main():
    thresholds = phase.gripper_thresholds()
    infos = {'train': E.load_info(E.TRAIN), 'held': E.load_info(E.HELD)}
    table = {}
    for group, seeds in SEEDS.items():
        info = infos['train' if group == 'strip' else 'held']
        models = ('strip-abs', 'strip-rel') if group == 'strip' else ('fp32-real', 'rel-real')
        print('\n== %s (%s / %s, seeds %s)' % (group, *models, seeds))
        print('ask   n  absolute relative stitched | stitched - absolute [95%] | phase of the asked frame')
        for name in ASKS:
            values = [{s: cm(row, s, group, name) for s in seeds} for row in models]
            episodes = sorted(values[0][seeds[0]])
            phases, pure, stitched = [], [[], []], []
            for e in episodes:
                frame, side = asked(info[e], name)
                at = phase.phases(info[e]['state'], thresholds)[frame]
                phases.append(at)
                # relative only when the rule makes the scored hand relative here
                relative = phase.REP_OF[at] == {'l': 1, 'r': 2}[side]
                for k in (0, 1):
                    pure[k].append(np.mean([values[k][s][e] for s in seeds]))
                stitched.append(pure[int(relative)][-1])
            share = {phase.NAMES[p]: int(n) for p, n in enumerate(np.bincount(phases, minlength=5)) if n}
            delta = interval(np.subtract(stitched, pure[0]))
            table['%s|%s' % (group, name)] = dict(n=len(episodes), absolute=float(np.mean(pure[0])),
                                                 relative=float(np.mean(pure[1])), stitched=float(np.mean(stitched)),
                                                 minus_absolute=delta, phases=share)
            print('%-5s %2d  %6.2f   %6.2f   %6.2f   | %+.2f [%+.2f, %+.2f] | %s' % (
                name, len(episodes), np.mean(pure[0]), np.mean(pure[1]), np.mean(stitched), *delta,
                ' '.join('%s %d' % kv for kv in share.items())))
    (HERE / 'stitch/table.json').write_text(json.dumps(table, indent=1))


if __name__ == '__main__':
    main()
