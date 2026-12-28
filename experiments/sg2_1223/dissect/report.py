"""Tables from inputs_*.json: error per phase, joint and hand distance, input swaps, and the direction of the sim-trained error."""
import json

import common as K
import numpy as np

GROUPS = {'real': ('smolvla_1223_s1', 'smolvla_1223_s2'), 'sim': ('smolvla_sim_s1', 'smolvla_sim_s2'),
          'room': ('smolvla_room_s1', 'smolvla_room_s2'), 'act': ('act_1223_s1',)}
PHASES = ('reach', 'grasp', 'handover', 'release')


def main():
    data = {r: json.loads((K.OUT / ('inputs_%s.json' % r)).read_text()) for rs in GROUPS.values() for r in rs
            if (K.OUT / ('inputs_%s.json' % r)).exists()}
    groups = {g: [r for r in rs if r in data] for g, rs in GROUPS.items()}
    groups = {g: rs for g, rs in groups.items() if rs}

    def pooled(runs, phase, get, old=None):
        """Per-run means over episodes (old: True = held-out 0-7, False = 8-13)."""
        return [float(np.mean([get(v) for e, v in data[r][phase].items() if old is None or (int(e) < 8) == old])) for r in runs]

    print('== hand error cm: mean of seeds [per seed], old / new held-out; average pose in brackets')
    for phase in PHASES:
        for g, runs in groups.items():
            per = pooled(runs, phase, lambda v: v['cm'])
            draws = [np.std([np.mean([v['cm_each_draw'][d] for v in data[r][phase].values()])
                             for d in range(len(next(iter(data[r][phase].values()))['cm_each_draw']))]) for r in runs]
            print('%-8s %-5s %.2f %s old %.2f new %.2f draw-std %.2f (avg %.1f) n=%d' % (
                phase, g, np.mean(per), np.round(per, 2), np.mean(pooled(runs, phase, lambda v: v['cm'], True)),
                np.mean(pooled(runs, phase, lambda v: v['cm'], False)), np.mean(draws),
                pooled(runs, phase, lambda v: v['cm_average'])[0], len(data[runs[0]][phase])))

    print('== mean absolute joint error, degrees (j1..j7)')
    for phase in PHASES:
        for g, runs in groups.items():
            j = np.mean([np.abs([v['joint_deg'] for v in data[r][phase].values()]).mean(0) for r in runs], axis=0)
            e = np.mean([np.array([v['tip_error'] for v in data[r][phase].values()]).mean(0) for r in runs], axis=0)
            print('%-8s %-5s joints %s | mean signed hand error xyz cm %s' % (phase, g, np.round(j, 1), np.round(e, 1)))

    print('== swap: moved_cm (predicted hand moves), then error cm after the swap minus before')
    for phase in PHASES:
        for g, runs in groups.items():
            names = list(next(iter(data[runs[0]][phase].values()))['swaps'])
            cells = []
            for name in names:
                moved = pooled(runs, phase, lambda v: v['swaps'][name]['moved_cm'])
                worse = pooled(runs, phase, lambda v: v['swaps'][name]['err_cm'] - v['cm'])
                cells.append('%s %.2f/%+.2f (seeds %s)' % (name, np.mean(moved), np.mean(worse), np.round(worse, 1).tolist()))
            print('%-8s %-5s %s' % (phase, g, ' | '.join(cells)))

    print('== sim-trained minus real-only prediction, mean hand offset cm (paired per episode), and vs the sim data target shift')
    eps = {n: K.episodes(n) for n in ('train', 'sim', 'room')}
    events = dict(reach=('grasp', 'l', 51), grasp=('grasp', 'l', 0), handover=('handover', 'r', 0), release=('release', 'r', 0))
    for phase, (event, side, before) in events.items():
        arm = slice(0, 7) if side == 'l' else slice(8, 15)

        def target(name):
            rows = [v['action'][max(v[event] - before, 0), arm] for v in eps[name].values() if v[event] is not None]
            return K.tip_cm(side, np.array(rows)).mean(0)

        for g in ('sim', 'room'):
            if g not in groups:
                continue
            offset = {}
            for e in data[groups['real'][0]][phase]:
                offset[e] = (np.mean([data[r][phase][e]['tip_pred'] for r in groups[g]], axis=0)
                             - np.mean([data[r][phase][e]['tip_pred'] for r in groups['real']], axis=0))
            mean = np.mean(list(offset.values()), axis=0)
            shift = target(g) - target('train')
            cos = float(mean @ shift / (np.linalg.norm(mean) * np.linalg.norm(shift) + 1e-9))
            print('%-8s %-5s offset %s (%.1f cm) | sim data shift %s (%.1f cm) | cos %.2f' % (
                phase, g, np.round(mean, 1), np.linalg.norm(mean), np.round(shift, 1), np.linalg.norm(shift), cos))


if __name__ == '__main__':
    main()
