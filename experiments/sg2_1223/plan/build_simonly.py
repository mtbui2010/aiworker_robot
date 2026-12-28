"""One aggregated sim set and the episode lists of the sim-only study, one recording day.

usage: build_simonly.py     writes plan/data/sg2_sim_all and plan/simonly_episodes.json (both kept if they exist)
Set = room2 + more + new + inside + pos. Only episodes of DAY are listed (the other day's stay in the set, unused). One episode
= one bottle place. Training subsets are nested: 50 random ones of room2 + more, then 200 and 1000 by adding others.
Held-out groups:
  held    : the last 40 new episodes by seed (random places of the region, close to training places)
  far50   : new episodes recorded at least 4 cm from every one of the 50 places (gen_inside.py); NOT far from 200 / 1000
  outside : 40 episodes of data_pos_1224 (same day), at least 4 cm from every place of the region's episodes
"""
import json
import shutil
import sys
from pathlib import Path

sys.dont_write_bytecode = True
import numpy as np
import pandas as pd

FT = Path(__import__('os').path.expandvars('$FT_ROOT'))
PLAN = FT / 'sg2_1223/plan'
DAY = '2026-12-18'
PARTS = [('local/sg2_sim_bin_room2', FT / 'data_room2_1224/lerobot/sg2_sim_bin_room2'),
         ('local/sg2_sim_bin_more', FT / 'data_more_1224/lerobot/sg2_sim_bin_more'),
         ('local/sg2_sim_bin_1218b', FT / 'data_simonly_1226/lerobot/sg2_sim_bin_1218b'),
         ('local/sg2_sim_bin_inside', FT / 'data_simonly_1226_inside/lerobot/sg2_sim_bin_inside'),
         ('local/sg2_sim_bin_pos', FT / 'data_pos_1224/lerobot/sg2_sim_bin_pos')]
OUT = PLAN / 'data/sg2_sim_all'
LISTS = PLAN / 'simonly_episodes.json'
HELD, SIZES, SEED = 40, (50, 200, 1000), 1226
FAR_M = 0.04


def lengths(root):
    table = pd.concat(pd.read_parquet(f) for f in sorted((root / 'meta/episodes').rglob('*.parquet')))
    return list(table.sort_values('episode_index')['length'])


def episode_metas(root):
    """meta.json of the recorded sim episode behind every dataset index."""
    folders = json.loads((root / 'meta/sim_episodes.json').read_text())
    return [json.loads((Path(folders[str(i)]) / 'meta.json').read_text()) for i in range(len(folders))]


def lists():
    parts = [episode_metas(root) for _, root in PARTS]
    offsets = np.cumsum([0] + [len(p) for p in parts])
    metas = sum(parts, [])
    xy = np.array([m['bottle_xy'] for m in metas])

    def of_day(part):
        return [int(offsets[part]) + i for i, m in enumerate(parts[part]) if m.get('day') == DAY]

    def by_seed(indices):
        return sorted(indices, key=lambda i: metas[i]['seed'])

    def gap_cm(group, train):
        return np.linalg.norm(xy[group][:, None] - xy[train][None], axis=2).min(1) * 100

    existing = of_day(0) + of_day(1)
    region = existing + of_day(2)
    # the 50-place set comes from the existing episodes only: gen_inside.py draws the same one before anything new exists
    fifty = [int(i) for i in np.random.default_rng(SEED).permutation(existing)[:SIZES[0]]]
    held = by_seed(of_day(2))[-HELD:]
    others = np.random.default_rng(SEED + 1).permutation([i for i in region if i not in held and i not in fifty])
    pool = fifty + [int(i) for i in others]
    assert len(held) == HELD and len(pool) >= max(SIZES), 'too few episodes of %s: %d + %d' % (DAY, len(pool), len(held))
    subsets = {str(n): sorted(pool[:n]) for n in SIZES}
    far = of_day(3)
    assert len(far) >= 30 and gap_cm(far, subsets['50']).min() >= FAR_M * 100, 'far50 episodes are missing or too near'
    candidates = of_day(4)
    outside = by_seed([i for i, gap in zip(candidates, gap_cm(candidates, region)) if gap >= FAR_M * 100])[:HELD]
    assert len(outside) >= 30, 'only %d outside episodes' % len(outside)
    groups = dict(held=held, far50=far, outside=outside)
    distances = {}
    for n, episodes in subsets.items():
        for name, group in groups.items():
            gap = gap_cm(group, episodes)
            distances.setdefault(n, {})[name] = [round(float(np.median(gap)), 1), round(float(gap.min()), 1)]
        print('%s places: nearest training place, median/min cm: %s'
              % (n, ', '.join('%s %.1f/%.1f' % (g, *distances[n][g]) for g in groups)))
    LISTS.write_text(json.dumps(dict(seed=SEED, day=DAY, **groups, subsets=subsets, nearest_cm=distances), indent=1))
    print('wrote %s: pool %d, groups %s' % (LISTS, len(pool), {k: len(v) for k, v in groups.items()}))


def main():
    if not (OUT / 'meta/info.json').exists():
        from lerobot.datasets.aggregate import aggregate_datasets
        partial = OUT.with_name(OUT.name + '.partial')
        shutil.rmtree(partial, ignore_errors=True)
        aggregate_datasets(repo_ids=[r for r, _ in PARTS], aggr_repo_id='local/sg2_sim_all',
                           roots=[p for _, p in PARTS], aggr_root=partial)
        partial.rename(OUT)
    assert lengths(OUT) == sum((lengths(p) for _, p in PARTS), []), 'aggregated set is not the parts in order'
    if LISTS.exists():
        print('kept', LISTS)
    else:
        lists()


if __name__ == '__main__':
    main()
