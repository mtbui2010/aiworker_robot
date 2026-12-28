"""Probe sg2-bin-v4: (4) paint a label on the bottle, (1) occlude patches and cameras. Paired by seed; writes results to OUT."""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, __import__('os').path.expandvars('$FT_ROOT/analysis'))
import label  # noqa: E402
import probe_lib as P  # noqa: E402

OUT = Path(__import__('os').path.expandvars('$FT_ROOT/analysis/out'))
OUT.mkdir(exist_ok=True)
SEEDS_FULL = list(range(8))
SEEDS_GRID = list(range(4))
PATCH = 64
client = P.make_client()


def chunks(frames, state, seeds):
    return [P.ask(client, frames, state, seed=s) for s in seeds]


def paired_distance(base, other):
    """Mean over seeds of the chunk distance (arms, left gripper, right gripper); each seed is its own control."""
    rows = [P.chunk_distance(a, b) for a, b in zip(base, other)]
    return [round(float(v), 4) for v in np.mean(rows, axis=0)]


def approach_index(df, n_obs):
    """Observation just before the left gripper first passes 0.5 (the reach), at least 1."""
    closing = np.nonzero(df['state_gripper_l_joint1'].to_numpy() > 0.5)[0]
    row = closing[0] if len(closing) else len(df) // 2
    return max(1, int(row * n_obs / len(df)) - 1)


results = {'label': {}, 'cameras': {}, 'grid': {}}

# ---- experiment 4: label painted on the bottle, first observation of each v4 run
runs = sorted(d.name for d in P.RUNS.glob('20261218_*_real') if d.name[9:15] >= '073048')
for run in runs:
    df, n_obs = P.load_run(run)
    frames, state = P.frames_of(run, 0), P.state_of(df, 0)
    cork = (*label.MANUAL_CORK[run[9:15]], *label.CORK_SIZE)
    labelled = dict(frames, head=label.add_label(frames['head'], cork))
    base = chunks(frames, state, SEEDS_FULL)
    results['label'][run[9:15]] = paired_distance(base, chunks(labelled, state, SEEDS_FULL))
    print('label', run[9:15], results['label'][run[9:15]], flush=True)

# ---- experiments 1: camera blackout and a patch grid, on two runs at the start and at the reach
for run in ('20261218_073400_131472_real', '20261218_073448_201505_real'):
    df, n_obs = P.load_run(run)
    for tag, index in (('start', 0), ('reach', approach_index(df, n_obs))):
        key = '%s_%s' % (run[9:15], tag)
        frames, state = P.frames_of(run, index), P.state_of(df, P.obs_row(df, n_obs, index))
        base = chunks(frames, state, SEEDS_FULL)
        results['cameras'][key] = {}
        for cam in P.CAMERAS:
            dark = dict(frames, **{cam: np.zeros_like(frames[cam])})
            results['cameras'][key][cam] = paired_distance(base, chunks(dark, state, SEEDS_FULL))
        print('cameras', key, results['cameras'][key], flush=True)
        head = frames['head']
        h, w, _ = head.shape
        grey = head.reshape(-1, 3).mean(axis=0).astype(np.uint8)
        rows, cols = -(-h // PATCH), -(-w // PATCH)
        base4 = base[:len(SEEDS_GRID)]
        grid = np.zeros((rows, cols))
        for r in range(rows):
            for c in range(cols):
                edited = head.copy()
                edited[r * PATCH:(r + 1) * PATCH, c * PATCH:(c + 1) * PATCH] = grey
                grid[r, c] = paired_distance(base4, chunks(dict(frames, head=edited), state, SEEDS_GRID))[0]
        results['grid'][key] = grid.round(4).tolist()
        np.save(OUT / ('grid_%s.npy' % key), grid)
        Image.fromarray(head).save(OUT / ('head_%s.png' % key))
        print('grid', key, 'median', round(float(np.median(grid)), 4), 'max', round(float(grid.max()), 4), flush=True)
(OUT / 'results.json').write_text(json.dumps(results, indent=1))
print('done')
