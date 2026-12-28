"""Added test T6: is the error at chunk step 49 a wrong place or a late hand?

Pre-stated (before computing): distance from the predicted point to the nearest point of the episode's OWN recorded hand
path (up to the grasp) below half of the error at the grasp time: mostly pace (on the path, not there yet); above 0.7 of
it: a wrong place. Second check: the chunk's end point of an ask made 30 and 15 frames before the grasp (all held-out,
real-only and 80% real, grasp_error predictions, 8 draws): if the error falls as the grasp nears, the policy corrects.
"""
import numpy as np

import analyze as A

print('lead 49, n = 14 held-out, both seeds (cm)')
for model in A.MODELS:
    rows = []
    for name in A.HELD:
        action = A.E[name + '/action']
        grasp = A.META[name]['grasp']
        path = A.tip_cm('l', action[max(grasp - 100, 0):grasp + 1, :7])
        end = path[-1]
        for seed in A.SEEDS:
            pred = A.full_tip(seed, model, name)
            distance = np.linalg.norm(path - pred, axis=1)
            at = int(distance.argmin())
            rows.append((np.linalg.norm(pred - end), distance.min(), len(path) - 1 - at, name))
    total, off, late = (np.array([r[k] for r in rows]) for k in range(3))
    worst = sorted(A.HELD, key=lambda n: -np.mean([r[0] for r in rows if r[3] == n]))[:5]
    sel = np.array([r[3] in worst for r in rows])
    print('%-4s error %.2f | off the own path %.2f (share %.2f) | frames short of the grasp: median %.0f | worst5: error %.2f off path %.2f, '
          'frames short %.0f' % (model, total.mean(), off.mean(), off.mean() / total.mean(), np.median(late), total[sel].mean(),
                                 off[sel].mean(), np.median(late[sel])))

meta = A.FACTS
asked = A.json.loads((A.DISSECT / 'grasp_error/meta.json').read_text())['asks']
preds = np.load(A.DISSECT / 'grasp_error/preds.npz')
index = {(a['key'], a['lead'], a['edit']): i for i, a in enumerate(asked)}
print('\nerror at the grasp time by how early the ask is (chunk step = frames left), grasp_error predictions, cm')
for model in preds.files:
    row = []
    for lead in (49, 30, 15, 0):
        errors = [np.linalg.norm(A.tip_cm('l', preds[model][index[n, lead, None]][:, lead]).mean(0) - A.held_target(n))
                  for n in A.HELD]
        row.append((np.mean(errors), max(errors)))
    print('%-8s ' % model + ' | '.join('lead %d mean %.2f max %.1f' % (l, m, x) for l, (m, x) in zip((49, 30, 15, 0), row)))
