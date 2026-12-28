"""Aggregated training sets and run configs of the co-training chain (pattern of ../build_cotrain.py).

usage: build_plan.py set room2|pos                 real + room2 (+ pos) under plan/data; prints the natural real share last
       build_plan.py config NAME SEED SET_ROOT     plan/configs/NAME.json from the real-only config of that seed
exit 3 = a sim set is not there yet (or still being written).
"""
import json
import shutil
import sys
from pathlib import Path

import pandas as pd

FT = Path(__import__('os').path.expandvars('$FT_ROOT'))
HERE = FT / 'sg2_1223'
PLAN = HERE / 'plan'
TASK = 'bin the green bottle'
SIM_EPISODES = 200
REAL = ('local/sg2_1223_train', FT / 'data_1223/lerobot/sg2_1223_train')
ROOM2 = ('local/sg2_sim_bin_room2', FT / 'data_room2_1224/lerobot/sg2_sim_bin_room2')
POS = ('local/sg2_sim_bin_pos', FT / 'data_pos_1224/lerobot/sg2_sim_bin_pos')
SETS = {'room2': [REAL, ROOM2], 'pos': [REAL, ROOM2, POS]}


def info(root):
    return json.loads((root / 'meta/info.json').read_text())


def check_ready(root, episodes):
    if not all((root / 'meta' / f).exists() for f in ('info.json', 'stats.json', 'tasks.parquet')):
        print('NOT READY: sim set %s does not exist (or is not finished)' % root, file=sys.stderr)
        sys.exit(3)
    found = info(root)['total_episodes']
    if found < episodes:
        print('NOT READY: %s has %d episodes, expected %d (still being written?)' % (root, found, episodes), file=sys.stderr)
        sys.exit(3)
    tasks = list(pd.read_parquet(root / 'meta/tasks.parquet').index)
    if tasks != [TASK]:
        sys.exit('task text of %s is %r, expected %r' % (root, tasks, TASK))


def build(name):
    parts = SETS[name]
    for _, root in parts:
        check_ready(root, 1 if root == REAL[1] else SIM_EPISODES)
    out = PLAN / 'data' / ('sg2_cotrain_' + name)
    if not (out / 'meta/info.json').exists():
        from lerobot.datasets.aggregate import aggregate_datasets
        partial = out.with_name(out.name + '.partial')     # renamed only when complete, so a killed build is redone
        shutil.rmtree(partial, ignore_errors=True)
        aggregate_datasets(repo_ids=[r for r, _ in parts], aggr_repo_id='local/sg2_cotrain_' + name,
                           roots=[p for _, p in parts], aggr_root=partial)
        partial.rename(out)
    total, real = info(out), info(REAL[1])
    assert total['total_episodes'] == sum(info(p)['total_episodes'] for _, p in parts), 'episode count differs'
    # the wrapper takes the first episodes as the real ones: check that the aggregation kept that order
    lengths = [pd.read_parquet(sorted((root / 'meta/episodes').rglob('*.parquet'))).sort_values('episode_index')['length']
               for root in (out, REAL[1])]
    assert list(lengths[0][:real['total_episodes']]) == list(lengths[1]), 'real episodes are not first'
    print('set %s: %d episodes, %d frames, %d real frames' % (name, total['total_episodes'], total['total_frames'],
                                                           real['total_frames']))
    print('%.4f' % (real['total_frames'] / total['total_frames']))


def config(name, seed, root):
    cfg = json.loads((HERE / ('smolvla_1223_s%s.json' % seed)).read_text())
    cfg['dataset'].update(repo_id='local/' + Path(root).name, root=str(root))
    cfg.update(output_dir=str(PLAN / 'runs' / name), job_name=name)
    (PLAN / 'configs').mkdir(exist_ok=True)
    (PLAN / 'configs' / (name + '.json')).write_text(json.dumps(cfg, indent=2))


if __name__ == '__main__':
    if sys.argv[1] == 'set':
        build(sys.argv[2])
    else:
        config(*sys.argv[2:5])
