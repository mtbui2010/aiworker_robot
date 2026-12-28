"""Occlusion grids on the two wrist cameras (arms and left-gripper effect), paired by seed, on the same 4 frames as probe.py."""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, __import__('os').path.expandvars('$FT_ROOT/analysis'))
import probe_lib as P  # noqa: E402

OUT = Path(__import__('os').path.expandvars('$FT_ROOT/analysis/out'))
SEEDS = list(range(4))
PATCH = 80
client = P.make_client()


def chunks(frames, state):
    return [P.ask(client, frames, state, seed=s) for s in SEEDS]


def delta(base, other):
    """Mean over seeds of (arms, left gripper) chunk distance."""
    rows = [P.chunk_distance(a, b)[:2] for a, b in zip(base, other)]
    return np.mean(rows, axis=0)


def approach_index(df, n_obs):
    closing = np.nonzero(df['state_gripper_l_joint1'].to_numpy() > 0.5)[0]
    row = closing[0] if len(closing) else len(df) // 2
    return max(1, int(row * n_obs / len(df)) - 1)


for run in ('20261218_073400_131472_real', '20261218_073448_201505_real'):
    df, n_obs = P.load_run(run)
    for tag, index in (('start', 0), ('reach', approach_index(df, n_obs))):
        frames, state = P.frames_of(run, index), P.state_of(df, P.obs_row(df, n_obs, index))
        base = chunks(frames, state)
        for cam in ('wrist_l', 'wrist_r'):
            img = frames[cam]
            h, w, _ = img.shape
            grey = img.reshape(-1, 3).mean(axis=0).astype(np.uint8)
            rows, cols = -(-h // PATCH), -(-w // PATCH)
            grid = np.zeros((rows, cols, 2))
            for r in range(rows):
                for c in range(cols):
                    edited = img.copy()
                    edited[r * PATCH:(r + 1) * PATCH, c * PATCH:(c + 1) * PATCH] = grey
                    grid[r, c] = delta(base, chunks(dict(frames, **{cam: edited}), state))
            key = '%s_%s_%s' % (run[9:15], tag, cam)
            np.save(OUT / ('wgrid_%s.npy' % key), grid)
            Image.fromarray(img).save(OUT / ('wimg_%s.png' % key))
            print(key, 'arms median %.4f max %.4f | left gripper median %.4f max %.4f'
                  % (np.median(grid[..., 0]), grid[..., 0].max(), np.median(grid[..., 1]), grid[..., 1].max()), flush=True)
print('done')
