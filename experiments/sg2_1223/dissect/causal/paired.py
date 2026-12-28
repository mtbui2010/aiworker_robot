"""Paired differences over the 14 held-out episodes (mean and 95% bootstrap range), from results.json."""
import json
from pathlib import Path

import numpy as np

R = json.loads((Path(__file__).parent / 'results.json').read_text())
rng = np.random.default_rng(0)


def show(label, a, b):
    d = np.subtract(a, b)
    means = d[rng.integers(len(d), size=(4000, len(d)))].mean(1)
    print('%-52s %+.2f [%+.2f, %+.2f]' % (label, d.mean(), *np.percentile(means, [2.5, 97.5])))


for m in ('real', 'e0', 'e6'):
    show('g49 %s: policy output - probe of expert states (cm)' % m, R['m2/output/%s/held' % m]['each'],
         R['m2/g49 expert %s/hand_cm' % m]['each'])
    show('g49 %s: probe of expert states - probe of connector' % m, R['m2/g49 expert %s/hand_cm' % m]['each'],
         R['m2/g49 connector head/hand_cm']['each'])
for m in ('e0', 'e6'):
    show('g49 %s - real: policy output error (cm)' % m, R['m2/output/%s/held' % m]['each'], R['m2/output/real/held']['each'])
    show('g49 %s - real: probe of expert states (cm)' % m, R['m2/g49 expert %s/hand_cm' % m]['each'],
         R['m2/g49 expert real/hand_cm']['each'])
    for lead in (49, 75, 100):
        show('lead %d %s - real: real/sim shift of the hand (cm)' % (lead, m), R['m1/%d/%s' % (lead, m)]['sim']['each'],
             R['m1/%d/real' % lead]['sim']['each'])
