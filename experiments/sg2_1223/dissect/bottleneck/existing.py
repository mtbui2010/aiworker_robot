"""Bottle removed (plate paste) from the grasp_error predictions already on disk: real-only, lead 49, 8 draws."""
import numpy as np

import analyze as A

asked = A.json.loads((A.DISSECT / 'grasp_error/meta.json').read_text())['asks']
preds = np.load(A.DISSECT / 'grasp_error/preds.npz')
index = {(a['key'], a['lead'], a['edit']): i for i, a in enumerate(asked)}
names = [n for n in A.HELD if (n, 49, 'removed') in index]


def tips(model, edit):
    return np.array([A.tip_cm('l', preds[model][index[n, 49, edit]][:, 49]).mean(0) for n in names])


models = ('real_s1', 'real_s2')
base = {m: tips(m, None) for m in models}
error = np.mean([np.linalg.norm(base[m] - np.array([A.held_target(n) for n in names]), axis=1) for m in models], axis=0)
worst = np.argsort(error)[::-1][:5]
rest = [i for i in range(len(names)) if i not in worst]
target = np.array([A.held_target(n) for n in names])
for edit in ('removed', 'same', 'left', 'right', 'up', 'down'):
    moved = np.mean([np.linalg.norm(tips(m, edit) - base[m], axis=1) for m in models], axis=0)
    change = np.mean([np.linalg.norm(tips(m, edit) - target, axis=1) - np.linalg.norm(base[m] - target, axis=1) for m in models], 0)
    print('%-8s n=%d moves %.2f (worst5 %.2f, others %.2f) | error change %+.2f (worst5 %+.2f)' % (
        edit, len(names), moved.mean(), moved[worst].mean(), moved[rest].mean(), change.mean(), change[worst].mean()))
