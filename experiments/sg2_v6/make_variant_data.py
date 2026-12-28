"""Build the v5 dataset variants for the "where is the bottle" experiment (the original data is not touched).

usage: make_variant_data.py            builds three copies next to the original:
  sg2_bin_v5_green_coords  state gets 2 extra numbers: the bottle position (x/848, y/480) found in the first head frame
  sg2_bin_v5_green_mask    head video keeps only the table area (x < MASK_X, y >= MASK_Y), the rest is painted grey
  sg2_bin_v5_green_both    both changes
The bottle position comes from analysis/out/bottle_map.json (green-blob detection on the first head frame of each episode).
"""
import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

FT = Path(__import__('os').path.expandvars('$FT_ROOT'))
SRC = FT / 'data_v5/lerobot/sg2_bin_v5_green'
WIDTH, HEIGHT = 848, 480
# Region kept in the head image: the bottle band (x 76-380, y 319-414) and the box at its right (x about 430-670, y 220-420),
# with a margin; the wall, chairs and laptop above and the far right are painted grey.
MASK_X, MASK_Y = 720, 200
HEAD = 'observation.images.head'


def copy_tables(dst):
    """Copy meta/ and data/; videos are linked or re-encoded later."""
    for part in ('meta', 'data'):
        shutil.copytree(SRC / part, dst / part)


def link_videos(dst, masked_head_dir=None):
    """Symlink every camera's videos to the original; the head one to the masked copy when given."""
    for cam in sorted((SRC / 'videos').iterdir()):
        target = masked_head_dir if (cam.name == HEAD and masked_head_dir) else cam
        (dst / 'videos').mkdir(exist_ok=True)
        (dst / 'videos' / cam.name).symlink_to(target)


def encode_masked_head(out_dir):
    """Re-encode the head videos with grey outside the kept region (same frame count, fps and pixel format)."""
    out_dir.mkdir(parents=True)
    box = 'drawbox=x=0:y=0:w=iw:h=%d:color=gray:t=fill,drawbox=x=%d:y=%d:w=iw-%d:h=ih-%d:color=gray:t=fill' % (
        MASK_Y, MASK_X, MASK_Y, MASK_X, MASK_Y)
    for video in sorted((SRC / 'videos' / HEAD).rglob('*.mp4')):
        target = out_dir / video.relative_to(SRC / 'videos' / HEAD)
        target.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', str(video), '-vf', box, '-c:v', 'libsvtav1',
                        '-pix_fmt', 'yuv420p', '-g', '2', '-crf', '30', '-r', '15', str(target)], check=True)


def add_coords(dst):
    """Append the bottle position to observation.state (parquet, info.json and stats.json)."""
    rows = {r['ep']: r['blob'][:2] for r in json.loads((FT / 'analysis/out/bottle_map.json').read_text())['rows']}
    for path in sorted((dst / 'data').rglob('*.parquet')):
        table = pq.read_table(path)
        episode = table['episode_index'].to_numpy()
        state = np.array(table['observation.state'].to_pylist(), dtype=np.float32)
        extra = np.array([[rows[int(e)][0] / WIDTH, rows[int(e)][1] / HEIGHT] for e in episode], dtype=np.float32)
        full = np.concatenate([state, extra], axis=1)
        table = table.set_column(table.schema.get_field_index('observation.state'), 'observation.state',
                                 pa.array(list(full), type=pa.list_(pa.float32())))
        pq.write_table(table, path)
        stats = json.loads((dst / 'meta/stats.json').read_text())
        quantiles = {'q01': 1, 'q10': 10, 'q50': 50, 'q90': 90, 'q99': 99}
        new = dict(min=full.min(0), max=full.max(0), mean=full.mean(0), std=full.std(0))
        new.update({k: np.percentile(full, q, axis=0) for k, q in quantiles.items()})
        stats['observation.state'] = {k: v.tolist() for k, v in new.items()} | {'count': [len(full)]}
        (dst / 'meta/stats.json').write_text(json.dumps(stats, indent=2))
    info = json.loads((dst / 'meta/info.json').read_text())
    feature = info['features']['observation.state']
    feature['shape'] = [18]
    feature['names'] = list(feature['names']) + ['bottle_x', 'bottle_y']
    (dst / 'meta/info.json').write_text(json.dumps(info, indent=2))


def build(name, coords, mask, masked_dir):
    dst = SRC.parent / ('sg2_bin_v5_green_' + name)
    if dst.exists():
        print('exists, skipped:', dst)
        return
    copy_tables(dst)
    link_videos(dst, masked_dir if mask else None)
    if coords:
        add_coords(dst)
    print('built', dst)


if __name__ == '__main__':
    masked = SRC.parent / 'sg2_bin_v5_green_mask_head'
    if not masked.exists():
        encode_masked_head(masked)
    build('coords', True, False, None)
    build('mask', False, True, masked)
    build('both', True, True, masked)
