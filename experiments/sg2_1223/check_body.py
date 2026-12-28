"""Head, lift and start pose of the raw recordings per day (read only): did the camera viewpoint or the start pose change?

usage: check_body.py
"""
import sys
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, __import__('os').path.expandvars('$WORK_ROOT/robot_teleop'))
from robot_teleop import export as X  # noqa: E402

from check_pauses import SETS  # noqa: E402


def main():
    for label, (raw, day) in SETS.items():
        body, start, names = [], [], None
        for folder in sorted((Path(raw) / day).iterdir()):
            if not (folder / 'DONE').is_file():
                continue
            meta, z = X.load_episode(raw, day + '/' + folder.name)
            names = meta['body_joints']
            body.append(np.median(z['body'], axis=0))
            start.append(z['state'][0])
        body, start = np.array(body), np.array(start)
        print(label, {n: (round(float(body[:, i].min()), 3), round(float(body[:, i].max()), 3)) for i, n in enumerate(names)},
              '| mean start pose left', np.round(start.mean(0)[:7], 2).tolist(), 'right', np.round(start.mean(0)[8:15], 2).tolist())


if __name__ == '__main__':
    main()
