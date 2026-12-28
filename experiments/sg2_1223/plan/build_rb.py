"""Sets of E7/E8: the real training episodes recorded on 2026-12-23 alone, and the same plus the rb sim set.

usage: build_rb.py new          plan/data/sg2_new_only        (E8, no sim)
       build_rb.py rb           plan/data/sg2_cotrain_rb      (E7: new-only real first, then sim; builds the former too)
       build_rb.py share        natural real share of E0 (real + room2), from the set chain_plan built
The last printed line is the number of real episodes (new, rb) or the share. exit 3 = the rb set is not finished.
"""
import json
import shutil
import sys

sys.dont_write_bytecode = True
import pandas as pd

import build_plan as B

DAY = '2026-12-23/'
NEW_EPISODES = 27
RB = ('local/sg2_sim_bin_rb', B.FT / 'data_rb_1225/lerobot/sg2_sim_bin_rb')
RB_DONE = B.FT / 'data_rb_1225/DONE'


def lengths(root):
    table = pd.concat(pd.read_parquet(f) for f in sorted((root / 'meta/episodes').rglob('*.parquet')))
    return list(table.sort_values('episode_index')['length'])


def publish(out, make):
    """Write through a .partial folder, so a killed build is redone."""
    if not (out / 'meta/info.json').exists():
        partial = out.with_name(out.name + '.partial')
        shutil.rmtree(partial, ignore_errors=True)
        make(partial)
        partial.rename(out)


def build_new():
    """The episodes whose raw recording is from DAY, as data_1223/mapping.json lists them (index, frame count)."""
    rows = json.loads((B.FT / 'data_1223/mapping.json').read_text())['sg2_1223_train']
    keep = [r for r in rows if r['raw'].startswith(DAY)]
    source = lengths(B.REAL[1])
    assert len(keep) == NEW_EPISODES, 'expected %d episodes of %s, found %d' % (NEW_EPISODES, DAY, len(keep))
    assert all(source[r['new']] == r['frames_after'] for r in rows), 'mapping.json does not match the dataset'
    out = B.PLAN / 'data/sg2_new_only'

    def make(folder):
        from lerobot.datasets.dataset_tools import delete_episodes
        from lerobot.datasets.lerobot_dataset import LeRobotDataset
        wanted = {r['new'] for r in keep}
        delete_episodes(LeRobotDataset(B.REAL[0], root=B.REAL[1]), [i for i in range(len(rows)) if i not in wanted],
                        output_dir=folder, repo_id='local/sg2_new_only')

    publish(out, make)
    assert lengths(out) == [r['frames_after'] for r in keep], 'subset differs from the chosen episodes'
    print('set new: %d episodes of %s (indices %d..%d of sg2_1223_train), %d frames'
          % (len(keep), DAY[:-1], keep[0]['new'], keep[-1]['new'], B.info(out)['total_frames']))
    return out


def build_rb():
    if not RB_DONE.exists():
        print('NOT READY: %s is missing (rb sim set not finished)' % RB_DONE, file=sys.stderr)
        sys.exit(3)
    B.check_ready(RB[1], B.SIM_EPISODES)
    new = build_new()
    out = B.PLAN / 'data/sg2_cotrain_rb'

    def make(folder):
        from lerobot.datasets.aggregate import aggregate_datasets
        aggregate_datasets(repo_ids=['local/sg2_new_only', RB[0]], aggr_repo_id='local/sg2_cotrain_rb',
                           roots=[new, RB[1]], aggr_root=folder)

    publish(out, make)
    assert lengths(out) == lengths(new) + lengths(RB[1]), 'aggregated set is not new-only followed by rb'
    print('set rb: %d episodes, %d frames, %d real frames'
          % (B.info(out)['total_episodes'], B.info(out)['total_frames'], B.info(new)['total_frames']))


if __name__ == '__main__':
    if sys.argv[1] == 'share':
        print('%.4f' % (B.info(B.REAL[1])['total_frames'] / B.info(B.PLAN / 'data/sg2_cotrain_room2')['total_frames']))
    else:
        {'new': build_new, 'rb': build_rb}[sys.argv[1]]()
        print(NEW_EPISODES)
