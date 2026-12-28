"""Which arm moves? For a few episodes print the range of both grippers and the total joint travel of both arms (state and action)."""
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

FT = Path(__import__('os').path.expandvars('$FT_ROOT'))
table = pq.read_table(FT / 'data_v5/lerobot/sg2_bin_v5_green/data/chunk-000/file-000.parquet',
                      columns=['episode_index', 'observation.state', 'action'])
episode = table['episode_index'].to_numpy()
state = np.array(table['observation.state'].to_pylist())
action = np.array(table['action'].to_pylist())
print('ep | gripper range L, R | joint travel L, R (state) | joint travel L, R (action)')
for ep in (0, 5, 20, 40, 58):
    s, a = state[episode == ep], action[episode == ep]
    travel = lambda x, cols: float(np.abs(np.diff(x[:, cols], axis=0)).sum())  # noqa: E731
    print(ep, '|', round(float(np.ptp(s[:, 7])), 2), round(float(np.ptp(s[:, 15])), 2), '|',
          round(travel(s, slice(0, 7)), 1), round(travel(s, slice(8, 15)), 1), '|',
          round(travel(a, slice(0, 7)), 1), round(travel(a, slice(8, 15)), 1))
both = sum(1 for ep in set(episode.tolist()) if np.ptp(state[episode == ep][:, 7]) > 0.3 and np.ptp(state[episode == ep][:, 15]) > 0.3)
print('episodes where both grippers move more than 0.3:', both)
