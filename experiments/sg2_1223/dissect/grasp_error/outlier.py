"""Training coverage around the far-forward held-out episode held11, and its error by lead."""
import json
from pathlib import Path

import numpy as np

data = json.loads((Path(__file__).resolve().parent / 'per_episode.json').read_text())
r = data['held11']
for lead, pred in r['pred']['real_s1'].items():
    print('held11 lead', lead, {m: round(float(np.linalg.norm(np.subtract(p[lead], r['target']))), 1) for m, p in r['pred'].items()})
for day in ('old', 'new'):
    rows = [v for v in data.values() if v['split'] == 'train' and v['day'] == day]
    x = np.array([v['target'][0] for v in rows])
    py = np.array([v['blob'][1] for v in rows])
    near = sum(np.hypot(*np.subtract(v['blob'], r['blob'])) < 40 for v in rows)
    print(day, 'train forward x max %.1f, count > 72 cm: %d, bottle image-y min %.0f, count y < 290: %d, within 40 px of held11: %d' % (
        x.max(), (x > 72).sum(), py.min(), (py < 290).sum(), near))
