"""Draw-to-draw scatter of the predicted gripper (cm): is a CPU/GPU difference within sampling noise?"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, __import__('os').path.expandvars('$FT_ROOT/analysis'))

import numpy as np

from fk_sg2 import tip_cm

for seed in (1000, 1001):
    tips = json.loads((HERE / f'smolvla-v5-s{seed}.json').read_text())['tips']
    for ask in ('g49', 'g100'):
        spread = {}
        for key, row in tips[ask].items():
            points = tip_cm('l', np.array(row['joints']))
            spread[key] = float(np.linalg.norm(points - points.mean(0), axis=1).mean())
        print(seed, ask, 'mean spread all33 %.1f | on the 6: %s' % (
            np.mean(list(spread.values())), ' '.join('%s %.1f' % (k, v) for k, v in spread.items() if k[0] == 'h')))
