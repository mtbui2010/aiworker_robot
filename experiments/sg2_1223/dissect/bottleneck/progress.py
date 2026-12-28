"""Count the predictions done per checkpoint and per group of asks."""
import collections
from pathlib import Path

import numpy as np

count = collections.Counter()
for key in np.load(Path(__file__).resolve().parent / 'preds_all.npz').files:
    name, _, ask = key.split('|')
    parts = ask.split('/')
    count[name, parts[0] + ':' + (parts[2] if parts[0] == 't3' else parts[2])] += 1
for name in sorted({k[0] for k in count}):
    print(name, sum(v for k, v in count.items() if k[0] == name), {k[1]: v for k, v in count.items() if k[0] == name})
