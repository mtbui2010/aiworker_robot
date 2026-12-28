"""The held-out table region: a strip on one side, chosen from the bottle place.

usage: strip.py [show]     writes plan/strip_episodes.json (kept if it exists); `show` only prints the places
The place is the left hand's position 0.2 s after the grasp (the measure of dissect/causal/render.py), taken from the joints in
the robot's base frame: x forward, y to the left. The strip is the N training episodes furthest to one side; the side is the
one where both recording days have more episodes in it. Held-out episodes beyond the same line are listed, not moved.
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
FT = Path(__import__('os').path.expandvars('$FT_ROOT'))
PLAN = FT / 'sg2_1223/plan'
sys.path.insert(0, str(FT / 'analysis'))
sys.path.insert(0, str(FT / 'sg2_1223'))

import numpy as np  # noqa: E402

import trim_plan as T  # noqa: E402
from fk_sg2 import tip_cm  # noqa: E402

N = 15
OUT = PLAN / 'strip_episodes.json'


def places(split, mapping):
    """{episode: (day, x cm, y cm)}."""
    root = FT / ('data_1223/lerobot/' + split)
    days = {m['new']: m['raw'].split('/')[0] for m in mapping[split]}
    out = {}
    for e, (state, _) in T.load(root).items():
        mid = (state[:, 7].min() + state[:, 7].max()) / 2
        grasp = int(np.nonzero((state[:-1, 7] <= mid) & (state[1:, 7] > mid))[0][0]) + 1
        x, y = tip_cm('l', state[min(grasp + 3, len(state) - 1), :7])[:2]
        out[e] = (days[e], float(x), float(y))
    return out


def main(show=False):
    mapping = json.loads((FT / 'data_1223/mapping.json').read_text())
    train, held = places('sg2_1223_train', mapping), places('sg2_1223_heldout', mapping)
    order = sorted(train, key=lambda e: train[e][2])
    sides = {'right (smallest y)': order[:N], 'left (largest y)': order[-N:]}
    days = sorted({v[0] for v in train.values()})
    for side, eps in sides.items():
        print(side, 'per day', [sum(train[e][0] == d for e in eps) for d in days], 'y from %.1f to %.1f cm'
              % (min(train[e][2] for e in eps), max(train[e][2] for e in eps)))
    for axis, i in (('x', 1), ('y', 2)):
        values = [v[i] for v in train.values()]
        print('%s of all training places: %.1f .. %.1f cm' % (axis, min(values), max(values)))
    if show:
        return
    side = max(sides, key=lambda s: min(sum(train[e][0] == d for e in sides[s]) for d in days))
    strip = sorted(sides[side])
    if side.startswith('right'):
        line = (train[order[N - 1]][2] + train[order[N]][2]) / 2
        inside = [e for e in sorted(held) if held[e][2] <= line]
    else:
        line = (train[order[-N]][2] + train[order[-N - 1]][2]) / 2
        inside = [e for e in sorted(held) if held[e][2] >= line]
    record = dict(side=side, line_y_cm=round(line, 1), strip_train_episodes=strip,
                  kept_train_episodes=sorted(set(train) - set(strip)), held_episodes_in_strip=inside,
                  places={'train': train, 'heldout': held})
    OUT.write_text(json.dumps(record, indent=1))
    print('strip:', side, 'line y %.1f cm | train taken out' % line, strip, '| held-out inside', inside,
          '| per day', [sum(train[e][0] == d for e in strip) for d in days])


if __name__ == '__main__':
    if OUT.exists() and sys.argv[1:] != ['show']:
        print(OUT, 'exists')
    else:
        main(sys.argv[1:] == ['show'])
