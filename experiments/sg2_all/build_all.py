"""Build the merged, trimmed training set sg2_bin_all from v4 (98 episodes) and v5 (59 minus the 8 held-out ones); sources are read only.

usage: build_all.py [--out ROOT] [--limit N]
  --out    target dataset root (default data_all/lerobot/sg2_bin_all; must not exist)
  --limit  only the first N episodes of each source (a quick test into another --out)
Every task becomes "bin the bottle". Still frames are cut with trim_plan.plan (all cameras, state and action together); the
videos are decoded at the kept frames and re-encoded with the LeRobot defaults (AV1, crf 30, g 2, the same as the sources).
State, action and image statistics are recomputed by LeRobot while saving. Writes ROOT/../../mapping.json:
new episode index -> source, old index, frames before/after, cut ranges (old frame numbers).
"""
import argparse
import json
import shutil
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
from lerobot.datasets.lerobot_dataset import LeRobotDataset, LeRobotDatasetMetadata
from lerobot.datasets.video_utils import decode_video_frames

import trim_plan as T
from measure import SOURCES

FT = Path(__import__('os').path.expandvars('$FT_ROOT'))
OUT = FT / 'data_all/lerobot/sg2_bin_all'
TASK = 'bin the bottle'
HELD_OUT_V5 = [3, 10, 17, 25, 32, 39, 46, 54]      # validation episodes of sg2_bin_v5_green: never in the training set
USER_FEATURES = ('action', 'observation.state', 'observation.images.head', 'observation.images.wrist_l', 'observation.images.wrist_r')
MIN_FREE_GB = 15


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


def cut_ranges(keep):
    """[(first, last)] old frame numbers of the cut runs."""
    return [(int(a), int(b) - 1) for a, b in T.runs(~keep)]


def decode_kept(meta, ep, key, times):
    """(k, H, W, 3) uint8 frames of one camera at the given episode-relative times."""
    row = meta.episodes[ep]
    start = row['videos/%s/from_timestamp' % key]
    frames = decode_video_frames(meta.root / meta.get_video_file_path(ep, key), [float(start + t) for t in times], 1e-4,
                                 backend='pyav', return_uint8=True)
    return frames.permute(0, 2, 3, 1).numpy()


def check_disk(path):
    free = shutil.disk_usage(path).free / 1e9
    if free < MIN_FREE_GB + 4:
        raise SystemExit('only %.1f GB free: the build (about 3 GB) would leave less than %d GB' % (free, MIN_FREE_GB))
    return free


def main(out, limit):
    out.parent.mkdir(parents=True, exist_ok=True)
    print('free before: %.1f GB' % check_disk(out.parent), flush=True)
    first = LeRobotDatasetMetadata('local/sg2_bin_v4', root=SOURCES['v4'])
    features = {k: first.features[k] for k in USER_FEATURES}
    ds = LeRobotDataset.create('local/sg2_bin_all', fps=T.FPS, features=features, root=out, robot_type=first.robot_type,
                               use_videos=True, streaming_encoding=True)
    mapping = []
    for name, root in SOURCES.items():
        meta = LeRobotDatasetMetadata('local/' + Path(root).name, root=root)
        assert meta.fps == T.FPS and all(meta.features[k] == features[k] for k in USER_FEATURES), 'features differ: ' + name
        data, times = T.load(root), timestamps(root)
        episodes = [e for e in sorted(data) if not (name == 'v5' and e in HELD_OUT_V5)][:limit]
        for ep in episodes:
            state, action = data[ep]
            keep, info = T.plan(state, action)
            idx = np.nonzero(keep)[0]
            cams = {k: decode_kept(meta, ep, k, times[ep][idx]) for k in meta.video_keys}
            for j, i in enumerate(idx):
                frame = {'observation.state': state[i].astype(np.float32), 'action': action[i].astype(np.float32), 'task': TASK}
                frame.update({k: cams[k][j] for k in cams})
                ds.add_frame(frame)
            ds.save_episode()
            mapping.append(dict(new=len(mapping), source=name, source_root=str(root), old=ep, frames_before=int(len(keep)),
                                frames_after=int(len(idx)), cut=cut_ranges(keep), old_task=meta.tasks.index[0]))
            print('%s ep %d -> %d: %d -> %d frames' % (name, ep, len(mapping) - 1, len(keep), len(idx)), flush=True)
    ds.finalize()
    held = dict(source='v5', root=SOURCES['v5'], episodes=HELD_OUT_V5)
    rules = dict(arm_thr_rad=T.ARM_THR, grip_thr=T.GRIP_THR, window_frames=2 * T.HALF + 1, lead_keep=T.LEAD_KEEP,
                 pause_max=T.PAUSE_MAX, pause_keep=T.PAUSE_KEEP, protect=T.PROTECT, task=TASK)
    path = out.parent.parent / ('mapping.json' if out == OUT else out.name + '_mapping.json')
    path.write_text(json.dumps(dict(dataset=str(out), held_out_not_included=held, trim_rules=rules, episodes=mapping), indent=1))
    print('wrote %s, %d episodes, %d frames, mapping %s' % (out, len(mapping), sum(m['frames_after'] for m in mapping), path))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path, default=OUT)
    parser.add_argument('--limit', type=int, default=None)
    args = parser.parse_args()
    main(args.out, args.limit)
