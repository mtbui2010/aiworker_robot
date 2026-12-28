"""Where is the green bottle in the first head frame of each episode? (CPU only, reads the dataset, writes analysis/out/bottle_map.json)

The bottle is found as the largest blob of strongly green pixels; the pixel centroid (x, y) of the 848x480 head image is reported with
the blob size. A coarse grid counts the episodes per cell, and the distance to the nearest other bottle shows how many episodes share
nearly the same position. Overlay images of the detections go to analysis/out/bottle_map_*.jpg so they can be checked by eye.
"""
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from lerobot.datasets.lerobot_dataset import LeRobotDataset

ROOT = Path(__import__('os').path.expandvars('$FT_ROOT/data_v5/lerobot/sg2_bin_v5_green'))
OUT = Path(__import__('os').path.expandvars('$FT_ROOT/analysis/out'))
VAL = [3, 10, 17, 25, 32, 39, 46, 54]


def green_blob(img):
    """(cx, cy, area) of the green pixels of an HxWx3 uint8 image, or None."""
    r, g, b = (img[..., i].astype(int) for i in range(3))
    mask = (g > r + 25) & (g > b + 5) & (g > 60)
    ys, xs = np.nonzero(mask)
    if len(xs) < 150:
        return None
    # the bottle is the densest cluster: keep pixels within 60 px of the median to drop stray green pixels
    cx, cy = np.median(xs), np.median(ys)
    keep = (abs(xs - cx) < 60) & (abs(ys - cy) < 60)
    return float(xs[keep].mean()), float(ys[keep].mean()), int(keep.sum())


def main():
    data = LeRobotDataset('local/sg2_bin_v5_green', root=ROOT)
    firsts = {}
    for i in range(len(data)):
        ep = int(data.hf_dataset[i]['episode_index'])
        firsts.setdefault(ep, i)
    rows = []
    for ep, idx in sorted(firsts.items()):
        frame = (data[idx]['observation.images.head'].permute(1, 2, 0).numpy() * 255).astype(np.uint8)
        blob = green_blob(frame)
        rows.append(dict(ep=ep, split='val' if ep in VAL else 'train', blob=blob))
        if ep in (0, 1, 2, 3, 4, 5, 6, 7):
            im = Image.fromarray(frame)
            if blob:
                d = ImageDraw.Draw(im)
                d.ellipse([blob[0] - 25, blob[1] - 25, blob[0] + 25, blob[1] + 25], outline=(255, 0, 0), width=4)
            im.resize((424, 240)).save(OUT / ('bottle_map_ep%02d.jpg' % ep))
    found = [r for r in rows if r['blob']]
    pts = np.array([[r['blob'][0], r['blob'][1]] for r in found])
    nearest = []
    for i, p in enumerate(pts):
        d = np.linalg.norm(pts - p, axis=1)
        d[i] = 1e9
        nearest.append(float(d.min()))
    # 4 columns x 3 rows grid over the 848x480 image
    grid = np.zeros((3, 4), int)
    for x, y in pts:
        grid[min(2, int(y / 160)), min(3, int(x / 212))] += 1
    summary = dict(episodes=len(rows), found=len(found), missing=[r['ep'] for r in rows if not r['blob']],
                   x_range=[float(pts[:, 0].min()), float(pts[:, 0].max())], y_range=[float(pts[:, 1].min()), float(pts[:, 1].max())],
                   nearest_px_median=float(np.median(nearest)), share_within_40px=float(np.mean(np.array(nearest) < 40)),
                   share_within_80px=float(np.mean(np.array(nearest) < 80)), grid_rows_y_cols_x=grid.tolist(), rows=rows)
    (OUT / 'bottle_map.json').write_text(json.dumps(summary, indent=1))
    print({k: v for k, v in summary.items() if k != 'rows'})


if __name__ == '__main__':
    main()
