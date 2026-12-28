"""Leader-command gaps (> 0.3 s) in the raw recordings: how many, how long, how far the command jumps across the gap (the export
interpolates a ramp there) and whether the joints moved meanwhile. v5 (12-18) and 12-23, read only.

usage: check_pauses.py
"""
import sys
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, __import__('os').path.expandvars('$WORK_ROOT/robot_teleop'))
from robot_teleop import export as X  # noqa: E402

SETS = {'12-18': (__import__('os').path.expandvars('$FT_ROOT/data_v5/raw'), '2026-12-18'),
        '12-23': (__import__('os').path.expandvars('$WORK_ROOT/aiworker_data/vla_train/bin_green_bottle_261223/raw'), '2026-12-23')}


def main():
    for label, (raw, day) in SETS.items():
        gaps, jumps, moved, episodes, total = [], [], [], 0, 0
        for folder in sorted((Path(raw) / day).iterdir()):
            if not (folder / 'DONE').is_file():
                continue
            meta, z = X.load_episode(raw, day + '/' + folder.name)
            total += 1
            start = X.first_data_time(meta, z, float(meta['started_at']), 'leader', 'filtered') + float(meta['started_at'])
            times = z['action_leader_l_t']
            found = [i for i in np.nonzero(np.diff(times) > 0.3)[0] if times[i] > start]
            episodes += bool(found)
            for i in found:
                gaps.append(times[i + 1] - times[i])
                jumps.append(max(np.abs(z[k][np.searchsorted(z[k + '_t'], times[i + 1])] - z[k][np.searchsorted(z[k + '_t'], times[i + 1]) - 1])[:7].max()
                                 for k in ('action_leader_l', 'action_leader_r')))
                state = z['state'][(z['state_t'] >= times[i] + 0.2) & (z['state_t'] <= times[i + 1])]
                moved.append(np.ptp(state, axis=0).max() if len(state) else 0.0)
        if not gaps:
            print(label, 'no gaps in', total, 'episodes')
            continue
        print('%s: %d gaps in %d of %d episodes | length s median %.2f max %.2f | command jump rad median %.3f max %.3f | '
              'joint travel during gap (after 0.2 s) median %.3f max %.3f' % (label, len(gaps), episodes, total, np.median(gaps),
              max(gaps), np.median(jumps), max(jumps), np.median(moved), max(moved)))


if __name__ == '__main__':
    main()
