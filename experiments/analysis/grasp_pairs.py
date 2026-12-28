"""Do episodes with a nearby bottle also grasp with a similar arm pose? (reads analysis/out/grasp_pose.json, offline)

Over all pairs of right-arm episodes: Spearman correlation between the bottle distance in the head image (pixels) and the distance of
the grasp pose (rad, 7 joints); and the mean pose distance of the 5 closest versus the 5 farthest bottle pairs per episode.
A clear positive correlation means the pose follows the bottle position; none means the pixels do not tell the grasp pose
(the head camera moved between episodes, or the operator used different arm configurations for the same place).
"""
import json
from pathlib import Path

import numpy as np

data = json.loads(Path(__import__('os').path.expandvars('$FT_ROOT/analysis/out/grasp_pose.json')).read_text())['episodes']
eps = [e for e in data if data[e]['arm'] == 'l']
pose = np.array([data[e]['pose'] for e in eps])
xy = np.array([data[e]['bottle'] for e in eps])
n = len(eps)
d_px = np.linalg.norm(xy[:, None] - xy[None], axis=2)
d_pose = np.linalg.norm(pose[:, None] - pose[None], axis=2)
iu = np.triu_indices(n, 1)


def rank(v):
    return np.argsort(np.argsort(v)).astype(float)


rho = float(np.corrcoef(rank(d_px[iu]), rank(d_pose[iu]))[0, 1])
near, far = [], []
for i in range(n):
    order = np.argsort(d_px[i])[1:]
    near.append(d_pose[i, order[:5]].mean())
    far.append(d_pose[i, order[-5:]].mean())
print('right-arm episodes: %d | Spearman(bottle distance, pose distance) = %.2f' % (n, rho))
print('pose distance (rad): 5 nearest bottles %.2f, 5 farthest %.2f' % (np.mean(near), np.mean(far)))
spread = pose.std(0)
print('std of each joint at grasp (rad):', np.round(spread, 2).tolist())
print('bottle x std %.0f px, y std %.0f px' % tuple(xy.std(0)))
