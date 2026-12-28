"""Shared by the small follow-up tables: episodes, held-out list and the M1/M3 predictions."""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
HERE = Path(__file__).resolve().parent
sys.path.insert(0, __import__('os').path.expandvars('$FT_ROOT/analysis'))

import numpy as np  # noqa: E402
from fk_sg2 import tip_cm  # noqa: E402

E = np.load(HERE / 'eps.npz')
META = json.loads((HERE / 'eps.json').read_text())
MODELS = ('real', 'e0', 'e6')
HELD = [n for n, m in META.items() if m['split'] == 'held']
TRAIN = [n for n, m in META.items() if m['split'] == 'train' and m['grasp'] is not None]
preds = dict(np.load(HERE / 'preds_m13.npz'))


def target(name, frame):
    a = E[name + '/action']
    return tip_cm('l', a[min(frame, len(a) - 1), :7])
