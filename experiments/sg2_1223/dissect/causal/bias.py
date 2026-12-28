"""Signed error (cm, arm base: x forward, y left, z up) of the held-out predictions at lead 49, real against sim images."""
import json
from pathlib import Path

import numpy as np

import analyze_lib as A

for model in A.MODELS:
    for lead in (49, 75, 100):
        names = [n for n in A.HELD if 'real|m1/%s/%d/real' % (n, lead) in A.preds]

        def tips(v):
            return np.stack([A.tip_cm('l', A.preds['%s|m1/%s/%d/%s' % (model, n, lead, v)][:, 49]).mean(0) for n in names])

        for v in ('sim', 'sim_head', 'sim_wrist_l', 'px'):
            d = tips(v) - tips('real')
            print('%-4s lead %-3d %-11s shift from real images: horizontal %.1f cm, vertical %.1f cm (mean signed %+.1f)' % (
                model, lead, v, np.linalg.norm(d[:, :2], axis=1).mean(), np.abs(d[:, 2]).mean(), d[:, 2].mean()))
for model in A.MODELS:
    for variant in ('real', 'sim', 'sim_head', 'sim_wrist_l'):
        d = np.stack([A.tip_cm('l', A.preds['%s|m1/%s/49/%s' % (model, n, variant)][:, 49]).mean(0)
                      - A.target(n, A.META[n]['grasp']) for n in A.HELD])
        print('%-4s %-11s bias %s | std %s | err %.1f | after removing the mean bias %.1f' % (
            model, variant, d.mean(0).round(1), d.std(0).round(1), np.linalg.norm(d, axis=1).mean(),
            np.linalg.norm(d - d.mean(0), axis=1).mean()))
