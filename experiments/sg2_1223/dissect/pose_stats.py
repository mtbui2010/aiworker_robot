"""Probe 4b: sim vs real poses at the grasp and hand-over, the approach timing, and the direction of the room models' error."""
import common as K
import numpy as np

LEADS = (100, 80, 60, 49, 30, 15)


def hand(eps, event, side, lead, source):
    """(n, 3) hand position `lead` frames before the event, and the episodes used."""
    arm = slice(0, 7) if side == 'l' else slice(8, 15)
    used = [e for e, v in eps.items() if v[event] is not None and v[event] >= lead]
    return K.tip_cm(side, np.array([eps[e][source][eps[e][event] - lead, arm] for e in used])), used


def main():
    data = {n: K.episodes(n) for n in ('train', 'held', 'sim', 'room')}
    for event, side in (('grasp', 'l'), ('handover', 'r'), ('release', 'r')):
        arm = slice(0, 7) if side == 'l' else slice(8, 15)
        for source in ('state', 'action'):
            real_tip = hand(data['train'], event, side, 0, source)[0]
            for name, eps in data.items():
                tip, used = hand(eps, event, side, 0, source)
                joints = np.degrees([eps[e][source][eps[e][event], arm] for e in used])
                real_joints = np.degrees([v[source][v[event], arm] for v in data['train'].values() if v[event] is not None])
                shift = tip.mean(0) - real_tip.mean(0)
                print('%-8s %-6s %-5s n=%3d tip mean %s std %s | shift vs real train %s = %.1f cm | joint mean shift deg %s | '
                      'joint std deg %s' % (event, source, name, len(used), np.round(tip.mean(0), 1), np.round(tip.std(0), 1),
                                            np.round(shift, 1), np.linalg.norm(shift),
                                            np.round(joints.mean(0) - real_joints.mean(0), 1), np.round(joints.std(0), 1)))
    print('\nhand distance (cm) still to travel to its own grasp pose, state, mean over episodes')
    for name, eps in data.items():
        row = []
        for lead in LEADS:
            tip, used = hand(eps, 'grasp', 'l', lead, 'state')
            end = K.tip_cm('l', np.array([eps[e]['state'][eps[e]['grasp'], 0:7] for e in used]))
            row.append('%d: %.1f (n=%d)' % (lead, np.linalg.norm(tip - end, axis=1).mean(), len(used)))
        grasps = [v['grasp'] for v in eps.values() if v['grasp'] is not None]
        lengths = [len(v['state']) for v in eps.values()]
        print('%-5s %s | grasp frame median %d, length median %d' % (name, '; '.join(row), np.median(grasps), np.median(lengths)))


if __name__ == '__main__':
    main()
