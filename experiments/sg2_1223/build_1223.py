"""Build the trimmed training set and the trimmed held-out set (adapted from sg2_all/build_all.py; sources are read only).

usage: build_1223.py
  data_1223/lerobot/sg2_1223_train    the 51 train episodes of sg2_bin_v5_green + 27 episodes of 12-23
  data_1223/lerobot/sg2_1223_heldout  14 episodes: first the 8 old held-out of v5, then 6 of 12-23 (never trained on)
Every task becomes "bin the green bottle". Still frames are cut with trim_plan.plan (copy of sg2_all/trim_plan.py).
Writes data_1223/mapping.json (new index -> source, old index, raw folder, frames before/after, cut ranges).
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True

import numpy as np
import pyarrow.parquet as pq
from lerobot.datasets.lerobot_dataset import LeRobotDataset, LeRobotDatasetMetadata
from lerobot.datasets.video_utils import decode_video_frames

import trim_plan as T

FT = Path(__import__('os').path.expandvars('$FT_ROOT'))
DATA = FT / 'data_1223'
SOURCES = {'v5': FT / 'data_v5/lerobot/sg2_bin_v5_green', 'new': DATA / 'lerobot/sg2_bin_1223_green'}
EXPORTS = {'v5': FT / 'data_v5/exports/sg2_bin_v5_green.json', 'new': DATA / 'exports/sg2_bin_1223_green.json'}
TASK = 'bin the green bottle'
HELD_OLD = [3, 10, 17, 25, 32, 39, 46, 54]
# every 5.5th of the 33 recordings of 12-23 in recording order: ep_0003, 0009, 0014, 0020, 0025, 0031
HELD_NEW_FOLDERS = [3, 9, 14, 20, 25, 31]
USER_FEATURES = ('action', 'observation.state', 'observation.images.head', 'observation.images.wrist_l', 'observation.images.wrist_r')


def raw_ids(name):
    """Raw episode id of every dataset index (the export skipped nothing, so it is the manifest order)."""
    return [e['id'] for e in json.loads(EXPORTS[name].read_text())['episodes']]


def timestamps(root):
    """{episode: timestamp array in frame order} from the source parquet files."""
    out = {}
    for f in sorted((Path(root) / 'data').rglob('*.parquet')):
        t = pq.read_table(f, columns=['episode_index', 'frame_index', 'timestamp'])
        ep, fr, ts = (t[c].to_numpy() for c in ('episode_index', 'frame_index', 'timestamp'))
        for e in np.unique(ep):
            sel = np.nonzero(ep == e)[0]
            out[int(e)] = ts[sel[np.argsort(fr[sel])]].astype(np.float64)
    return out


def decode_kept(meta, ep, key, times):
    """(k, H, W, 3) uint8 frames of one camera at the given episode-relative times."""
    start = meta.episodes[ep]['videos/%s/from_timestamp' % key]
    frames = decode_video_frames(meta.root / meta.get_video_file_path(ep, key), [float(start + t) for t in times], 1e-4,
                                 backend='pyav', return_uint8=True)
    return frames.permute(0, 2, 3, 1).numpy()


def build(out_name, picks, metas, features, robot_type):
    """Write one dataset from the (source, old episode) picks; returns the mapping rows."""
    out = DATA / 'lerobot' / out_name
    ds = LeRobotDataset.create('local/' + out_name, fps=T.FPS, features=features, root=out, robot_type=robot_type,
                               use_videos=True, streaming_encoding=True)
    mapping = []
    for name, ep in picks:
        meta, data, times, ids = metas[name]
        state, action = data[ep]
        keep = T.plan(state, action)[0]
        idx = np.nonzero(keep)[0]
        cams = {k: decode_kept(meta, ep, k, times[ep][idx]) for k in meta.video_keys}
        for j, i in enumerate(idx):
            frame = {'observation.state': state[i].astype(np.float32), 'action': action[i].astype(np.float32), 'task': TASK}
            frame.update({k: cams[k][j] for k in cams})
            ds.add_frame(frame)
        ds.save_episode()
        mapping.append(dict(new=len(mapping), source=name, old=ep, raw=ids[ep], frames_before=int(len(keep)),
                            frames_after=int(len(idx)), cut=[(int(a), int(b) - 1) for a, b in T.runs(~keep)]))
        print('%s: %s ep %d (%s) -> %d: %d -> %d frames' % (out_name, name, ep, ids[ep], len(mapping) - 1, len(keep), len(idx)), flush=True)
    ds.finalize()
    return mapping


def main():
    metas = {}
    for name, root in SOURCES.items():
        meta = LeRobotDatasetMetadata('local/' + root.name, root=root)
        ids = raw_ids(name)
        assert meta.total_episodes == len(ids), 'export skipped episodes: ' + name
        metas[name] = (meta, T.load(root), timestamps(root), ids)
    first = metas['v5'][0]
    features = {k: first.features[k] for k in USER_FEATURES}
    assert all(metas['new'][0].features[k] == features[k] for k in USER_FEATURES), 'features differ'
    held_new = [metas['new'][3].index('2026-12-23/ep_%04d' % n) for n in HELD_NEW_FOLDERS]
    train = [('v5', e) for e in sorted(metas['v5'][1]) if e not in HELD_OLD]
    train += [('new', e) for e in sorted(metas['new'][1]) if e not in held_new]
    held = [('v5', e) for e in HELD_OLD] + [('new', e) for e in held_new]
    result = dict(task=TASK, held_old=HELD_OLD, held_new=[metas['new'][3][e] for e in held_new])
    for out_name, picks in (('sg2_1223_train', train), ('sg2_1223_heldout', held)):
        result[out_name] = build(out_name, picks, metas, features, first.robot_type)
    (DATA / 'mapping.json').write_text(json.dumps(result, indent=1))
    for out_name in ('sg2_1223_train', 'sg2_1223_heldout'):
        rows = result[out_name]
        for src in ('v5', 'new'):
            sel = [m for m in rows if m['source'] == src]
            before, after = sum(m['frames_before'] for m in sel), sum(m['frames_after'] for m in sel)
            print('%s %s: %d episodes, %d -> %d frames (%.1f %% cut)' % (out_name, src, len(sel), before, after,
                                                                      100 * (1 - after / before)))


if __name__ == '__main__':
    main()
