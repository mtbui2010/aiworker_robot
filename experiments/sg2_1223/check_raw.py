"""Look at the raw episodes: how the v5 trim start relates to the stream starts, and the stream gaps of the 12-23 episodes (read only).

usage: check_raw.py
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, __import__('os').path.expandvars('$WORK_ROOT/robot_teleop'))
sys.dont_write_bytecode = True
from robot_teleop import export as X  # noqa: E402

V5 = Path(__import__('os').path.expandvars('$FT_ROOT/data_v5'))
NEW = Path(__import__('os').path.expandvars('$WORK_ROOT/aiworker_data/vla_train/bin_green_bottle_261223/raw'))


def main():
    manifest = json.loads((V5 / 'exports/sg2_bin_v5_green.json').read_text())
    diffs = []
    for entry in manifest['episodes']:
        meta, z = X.load_episode(V5 / 'raw', entry['id'])
        first = X.first_data_time(meta, z, float(meta['started_at']), 'leader', 'filtered')
        diffs.append(entry['trim_start_s'] - first)
    print('v5 trim_start - first_data_time: min %.3f median %.3f max %.3f' % (min(diffs), np.median(diffs), max(diffs)))
    for ep in sorted((NEW / '2026-12-23').iterdir()):
        meta, z = X.load_episode(NEW, '2026-12-23/' + ep.name)
        t0 = float(meta['started_at'])
        first = X.first_data_time(meta, z, t0, 'leader', 'filtered')
        gaps = {}
        for key in ('state', 'action_leader_l', 'action_leader_r', 'head', 'wrist_l', 'wrist_r'):
            ts = z[key + '_t'] - t0
            d = np.diff(ts[ts >= first])
            gaps[key] = round(float(d.max()), 2)
        print(ep.name, meta['label'], 'dur %.1f first %.2f' % (meta['duration_s'], first), 'max gap', gaps, 'events', meta.get('events'))


if __name__ == '__main__':
    main()
