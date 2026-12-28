"""Print the right gripper value every 25 frames for a few episodes, with the detected grasp frame (sanity check of grasp_pose.py)."""
import json
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

FT = Path(__import__('os').path.expandvars('$FT_ROOT'))
table = pq.read_table(FT / 'data_v5/lerobot/sg2_bin_v5_green/data/chunk-000/file-000.parquet', columns=['episode_index', 'observation.state'])
episode = table['episode_index'].to_numpy()
state = np.array(table['observation.state'].to_pylist())
found = json.loads((FT / 'analysis/out/grasp_pose.json').read_text())['episodes']
for ep in (0, 5, 20, 40):
    g = state[episode == ep][:, 7]
    print('ep', ep, 'grasp frame', found[str(ep)]['frame'], 'of', len(g), '| gripper', np.round(g[::25], 2).tolist())
