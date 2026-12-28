"""Tables of A: left-hand error (cm) of the chunk asked t seconds after the start, with baselines and demo spread."""
import json

import numpy as np

import analyze_lib as A

HERE = A.HERE
preds = np.load(HERE / 'preds_early.npz')
places = json.loads((HERE / 'places.json').read_text())
bottle = places['real_train']
train = [n for n, m in A.META.items() if m['split'] == 'train']
STEPS = (15, 49)
norm = lambda v: np.linalg.norm(v, axis=-1)  # noqa: E731
tips = {n: A.tip_cm('l', A.E[n + '/action'][:, :7]) for n in A.META}


def truth(name, t):
    """(50, 3) recorded command positions of the chunk asked at t seconds."""
    return tips[name][np.minimum(15 * t + np.arange(50), len(tips[name]) - 1)]


def predicted(model, name, t):
    return A.tip_cm('l', preds['%s|%s/%d' % (model, name, t)][:50])


def row(values):
    e = np.stack(values)  # (episodes, 50)
    return '%.2f / %.2f / %.2f' % (e[:, STEPS[0]].mean(), e[:, STEPS[1]].mean(), e.mean())


print('error cm at chunk step 15 (1 s ahead) / step 49 (3.3 s ahead) / mean of steps 0-49')
for t in (1, 2, 3, 4, 5):
    print('\nasked %d s after start' % t)
    for base in ('real', 'e0'):
        for split, names in (('train', train), ('held', A.HELD)):
            for seed in (1, 2):
                model = '%s_s%d' % (base, seed)
                print('  %-8s %-5s %s' % (model, split, row([norm(predicted(model, n, t) - truth(n, t)) for n in names])))
    mean, quad, pair = [], [], []
    for n in train:  # trivial answers and the spread of the demonstrator, leave the episode out
        day = [m for m in train if m != n and A.META[m]['day'] == A.META[n]['day']]
        mean.append(norm(np.mean([truth(m, t) for m in day], 0) - truth(n, t)))
        if n in bottle:
            used = [m for m in day if m in bottle]
            design = lambda ms: np.array([[1, x, y, x * x, x * y, y * y] for x, y in (bottle[m] for m in ms)])
            target = np.stack([truth(m, t).ravel() for m in used])
            coef = np.linalg.lstsq(design(used), target, rcond=None)[0]
            quad.append(norm((design([n]) @ coef).reshape(50, 3) - truth(n, t)))
            near = [m for m in used if np.linalg.norm(np.subtract(bottle[m], bottle[n])) < 0.03]
            pair += [norm(truth(m, t) - truth(n, t)) / np.sqrt(2) for m in near]
    print('  day-mean trajectory      %s' % row(mean))
    print('  quadratic on bottle (LOO) %s' % row(quad))
    print('  demos with bottle < 3 cm, difference/sqrt2 (n=%d) %s' % (len(pair), row(pair)))
