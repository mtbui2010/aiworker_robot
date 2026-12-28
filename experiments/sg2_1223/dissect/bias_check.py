"""Does the extra grasp error of the sim-trained models go away when their constant offset from the real-only models is removed?"""
import json

import common as K
import numpy as np

GROUPS = {'real': ('smolvla_1223_s1', 'smolvla_1223_s2'), 'sim': ('smolvla_sim_s1', 'smolvla_sim_s2'),
          'room': ('smolvla_room_s1', 'smolvla_room_s2')}


def main():
    data = {r: json.loads((K.OUT / ('inputs_%s.json' % r)).read_text()) for rs in GROUPS.values() for r in rs}
    eps = sorted(data['smolvla_1223_s1']['grasp'], key=int)
    error = {g: np.array([np.mean([data[r]['grasp'][e]['tip_error'] for r in rs], axis=0) for e in eps]) for g, rs in GROUPS.items()}
    cm = {g: np.array([np.mean([data[r]['grasp'][e]['cm'] for r in rs]) for e in eps]) for g, rs in GROUPS.items()}
    old = np.array([int(e) < 8 for e in eps])
    rng = np.random.default_rng(0)
    for g in ('sim', 'room'):
        diff = cm[g] - cm['real']
        boot = [diff[rng.integers(0, len(diff), len(diff))].mean() for _ in range(5000)]
        offset = (error[g] - error['real']).mean(0)
        fixed = np.linalg.norm(error[g] - offset, axis=1)
        print('%-4s minus real %+.2f cm (95%% %+.2f..%+.2f, worse on %d/%d) | offset xyz %s | error with offset removed %.2f vs real %.2f' % (
            g, diff.mean(), *np.percentile(boot, [2.5, 97.5]), int((diff > 0).sum()), len(diff), np.round(offset, 2),
            fixed.mean(), np.linalg.norm(error['real'], axis=1).mean()))
    for g in GROUPS:
        print('%-4s signed error old %s new %s' % (g, np.round(error[g][old].mean(0), 1), np.round(error[g][~old].mean(0), 1)))


if __name__ == '__main__':
    main()
