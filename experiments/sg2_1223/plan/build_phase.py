"""Per-frame sampling weights of E9: 3 around the grasp, 2 around the handover, 1 elsewhere (release included).

usage: build_phase.py SET_ROOT OUT_NPY     weights indexed by the dataset's frame index
Grasp and handover come from episode_info of ../eval_1223.py (gripper channels). A window is [event-60, event+15] frames
(15 fps: 4 s before to 1 s after); overlapping windows take the larger weight; an event that is not found weighs nothing.
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pandas as pd

from eval_1223 import episode_info

BEFORE, AFTER = 60, 15
GRASP_WEIGHT, HANDOVER_WEIGHT = 3, 2


def episode_weights(state):
    info = episode_info(state, None)
    weights = np.ones(len(state), dtype=np.int8)
    for event, weight in ((info['right_close'], HANDOVER_WEIGHT), (info['grasp'], GRASP_WEIGHT)):
        if event is not None:
            window = weights[max(0, event - BEFORE):event + AFTER + 1]
            np.maximum(window, weight, out=window)
    return weights, info['grasp'] is None, info['right_close'] is None


def main(root, out):
    table = pd.concat(pd.read_parquet(f, columns=['index', 'episode_index', 'observation.state'])
                      for f in sorted((Path(root) / 'data').rglob('*.parquet'))).sort_values('index')
    assert (table['index'].to_numpy() == np.arange(len(table))).all(), 'frame indices are not 0..N-1'
    parts, no_grasp, no_handover = [], [], []
    for episode, rows in table.groupby('episode_index', sort=True):
        weights, missed_grasp, missed_handover = episode_weights(np.stack(rows['observation.state'].to_numpy()))
        parts.append(weights)
        no_grasp += [int(episode)] if missed_grasp else []
        no_handover += [int(episode)] if missed_handover else []
    weights = np.concatenate(parts)
    np.save(out, weights)
    print('phase weights: %d episodes, %d frames, weight 3: %d, weight 2: %d | no grasp in %d %s | no handover in %d %s'
          % (len(parts), len(weights), (weights == 3).sum(), (weights == 2).sum(),
             len(no_grasp), no_grasp[:20], len(no_handover), no_handover[:20]))


if __name__ == '__main__':
    main(*sys.argv[1:3])
