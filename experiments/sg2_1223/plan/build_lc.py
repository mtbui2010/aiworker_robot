"""Nested real-demo subsets of the learning curve (20 in 40 in 60 of the 78 training episodes).

usage: build_lc.py     writes plan/lc_episodes.json (kept if it exists)
Each recording day keeps the 51:27 ratio. "Bottle place" = left gripper position at the grasp; inside a day the episodes are
clustered by place (k-means, 6) and ordered so that every prefix takes about the same share of each cluster.
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, __import__('os').path.expandvars('$FT_ROOT/analysis'))

import numpy as np

SEED = 1225
CLUSTERS = 6
SIZES = {20: {'v5': 13, 'new': 7}, 40: {'v5': 26, 'new': 14}, 60: {'v5': 39, 'new': 21}}
OUT = Path(__file__).resolve().parent / 'lc_episodes.json'


def kmeans(points, k, rng):
    centres = points[rng.choice(len(points), k, replace=False)]
    for _ in range(50):
        labels = ((points[:, None] - centres[None]) ** 2).sum(-1).argmin(1)
        centres = np.array([points[labels == c].mean(0) if (labels == c).any() else centres[c] for c in range(k)])
    return labels


def spread_order(episodes, places, rng):
    """Member j of a cluster of size n gets the key (j + u) / n, so sorting by key mixes the clusters in proportion."""
    labels = kmeans(places, CLUSTERS, rng)
    keys = {}
    for cluster in range(CLUSTERS):
        members = rng.permutation(np.nonzero(labels == cluster)[0])
        offset = rng.random()
        for j, member in enumerate(members):
            keys[episodes[member]] = (j + offset) / len(members)
    return sorted(episodes, key=keys.get)


def main():
    if OUT.exists():
        print('kept', OUT)
        return
    import trim_plan as T
    from fk_sg2 import tip_cm

    ft = Path(__import__('os').path.expandvars('$FT_ROOT'))
    rows = json.loads((ft / 'data_1223/mapping.json').read_text())['sg2_1223_train']
    states = T.load(ft / 'data_1223/lerobot/sg2_1223_train')
    place = {e: tip_cm('l', state[T.grasp_frame(state), 0:7]) for e, (state, _) in states.items()}
    rng = np.random.default_rng(SEED)
    order = {}
    for day in ('v5', 'new'):
        episodes = [r['new'] for r in rows if r['source'] == day]
        order[day] = spread_order(episodes, np.array([place[e] for e in episodes]), rng)
    subsets = {str(n): sorted(int(e) for day, count in quota.items() for e in order[day][:count]) for n, quota in SIZES.items()}
    assert set(subsets['20']) < set(subsets['40']) < set(subsets['60']) and [len(v) for v in subsets.values()] == [20, 40, 60]
    everything = np.array([place[e] for e in sorted(place)])
    for n, episodes in list(subsets.items()) + [('78', sorted(place))]:
        points = np.array([place[e] for e in episodes])
        print('%s demos: %d of 12-23 | grasp place std %s cm, range %s cm'
              % (n, sum(e >= 51 for e in episodes), np.round(points.std(0), 1), np.round(np.ptp(points, axis=0), 1)))
    OUT.write_text(json.dumps(dict(seed=SEED, note='indices into data_1223/lerobot/sg2_1223_train', subsets=subsets), indent=1))
    print('wrote', OUT, len(everything), 'episodes placed')


if __name__ == '__main__':
    main()
