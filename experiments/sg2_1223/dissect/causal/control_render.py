"""Control, sim python: clean renders (as in M1 and M3) of sim episodes the co-trained models were trained on.

Same state, bottle and box as the recorded (randomised) training frames. writes sim_ctrl.npz and sim_ctrl.json
"""
import json
from pathlib import Path

import numpy as np

import render as R

DATA = Path(__import__('os').path.expandvars('$FT_ROOT/data_room2_1224'))
N = 20

folders = json.loads(next((DATA / 'lerobot').iterdir()).joinpath('meta/sim_episodes.json').read_text())
out, info = {}, {}
for index in range(N):
    folder = Path(folders[str(index)])
    streams = np.load(folder / 'streams.npz')
    state, action = streams['state'], streams['action']
    closed = state[:, 7] > (state[:, 7].min() + state[:, 7].max()) / 2
    grasp = int(np.nonzero(~closed[:-1] & closed[1:])[0][0]) + 1
    meta = json.loads((folder / 'meta.json').read_text())
    R.pose(state[grasp - 49], np.median(streams['body'], 0), meta['bottle_xy'], meta['box_pose'])
    for cam, img in R.render().items():
        out['%d/%s' % (index, cam)] = img
    out['%d/state' % index], out['%d/action' % index] = state, action
    info[str(index)] = dict(grasp=grasp, day=meta['day'], bottle=meta['bottle_xy'])
np.savez_compressed(R.HERE / 'sim_ctrl.npz', **out)
(R.HERE / 'sim_ctrl.json').write_text(json.dumps(info))
print('rendered', len(info))
