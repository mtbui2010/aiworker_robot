"""Verify a built set against its sources: counts, tasks, held-out episodes absent, state/action equal to the source at the kept
frames, images close to the source frames (PSNR), and one frame per camera per source saved as JPEG to look at.

usage: verify_all.py DATASET_ROOT MAPPING_JSON OUT_DIR_FOR_JPEGS
"""
import json
import sys
from pathlib import Path

import numpy as np
from lerobot.datasets.lerobot_dataset import LeRobotDataset
from PIL import Image

import trim_plan as T
from build_all import HELD_OUT_V5, TASK, decode_kept, timestamps

CAMS = ('observation.images.head', 'observation.images.wrist_l', 'observation.images.wrist_r')


def psnr(a, b):
    mse = np.mean((a.astype(np.float64) - b.astype(np.float64)) ** 2)
    return 99.0 if mse == 0 else 10 * np.log10(255 ** 2 / mse)


def main(root, mapping_path, jpeg_dir):
    mapping = json.loads(Path(mapping_path).read_text())['episodes']
    ds = LeRobotDataset('local/sg2_bin_all', root=root, video_backend='pyav')
    meta = ds.meta
    print('episodes %d (mapping %d) | frames %d (mapping %d) | fps %d | tasks %s' % (
        meta.total_episodes, len(mapping), meta.total_frames, sum(m['frames_after'] for m in mapping), meta.fps, list(meta.tasks.index)))
    assert list(meta.tasks.index) == [TASK]
    inside = [m for m in mapping if m['source'] == 'v5' and m['old'] in HELD_OUT_V5]
    print('held-out v5 episodes inside:', inside or 'none', '| per source:',
          {s: sum(1 for m in mapping if m['source'] == s) for s in ('v4', 'v5')})
    lengths = meta.episodes['length']
    assert all(lengths[m['new']] == m['frames_after'] for m in mapping), 'episode lengths differ from the mapping'
    sources, src_cache = {}, {}
    from lerobot.datasets.lerobot_dataset import LeRobotDatasetMetadata
    first_index = np.r_[0, np.cumsum(lengths)]
    worst_psnr, max_diff = 99.0, 0.0
    jpeg_dir = Path(jpeg_dir)
    jpeg_dir.mkdir(parents=True, exist_ok=True)
    for name in ('v4', 'v5'):
        picks = [m for m in mapping if m['source'] == name]
        if not picks:
            continue
        root_src = picks[0]['source_root']
        sources[name] = LeRobotDatasetMetadata('local/' + Path(root_src).name, root=root_src)
        src_cache[name] = (T.load(root_src), timestamps(root_src))
        for m in (picks[0], picks[-1]):
            state, action = src_cache[name][0][m['old']]
            keep = T.plan(state, action)[0]
            idx = np.nonzero(keep)[0]
            for j in (0, len(idx) // 2, len(idx) - 1):
                item = ds[int(first_index[m['new']] + j)]
                max_diff = max(max_diff, float(np.abs(item['observation.state'].numpy() - state[idx[j]]).max()),
                               float(np.abs(item['action'].numpy() - action[idx[j]]).max()))
                assert item['task'] == TASK
                for cam in CAMS:
                    new = (item[cam].permute(1, 2, 0).numpy() * 255).round().astype(np.uint8)
                    old = decode_kept(sources[name], m['old'], cam, src_cache[name][1][m['old']][idx[j:j + 1]])[0]
                    worst_psnr = min(worst_psnr, psnr(new, old))
                    if m is picks[0] and j == len(idx) // 2:
                        Image.fromarray(new).save(jpeg_dir / ('%s_ep%d_%s.jpg' % (name, m['old'], cam.split('.')[-1])))
    print('state/action max |new - source| at kept frames: %.2e | worst image PSNR new vs source: %.1f dB' % (max_diff, worst_psnr))
    print('jpegs in', jpeg_dir)


if __name__ == '__main__':
    main(*sys.argv[1:4])
