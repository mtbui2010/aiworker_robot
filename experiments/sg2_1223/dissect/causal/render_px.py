"""M1 sensitivity: the bottle moved so that its head-image position in sim equals the real one. writes sim_px.npz."""
import json

import numpy as np

import render as R

rows = json.loads((R.HERE / 'match.json').read_text())
out, info = {}, {}
for name, row in rows.items():
    m = R.META[name]
    target = R.green_blob(R.E[name + '/0/head'])
    state, box = R.E[name + '/state'][0], row['box']

    def blob(xy):
        R.pose(state, m['body'], xy, box)
        return R.green_blob(R.render()['head'])

    xy = np.array(row['bottle'])
    for _ in range(3):
        here = blob(xy)
        jac = np.stack([(blob(xy + d) - here) / 0.02 for d in (np.array([0.02, 0]), np.array([0, 0.02]))], 1)
        xy = xy + np.linalg.solve(jac, target - here)
    info[name] = dict(moved_cm=float(100 * np.linalg.norm(xy - row['bottle'])), left_px=float(np.linalg.norm(blob(xy) - target)))
    for lead in (100, 75, 49):
        if str(lead) in row['leads']:
            R.pose(R.E[name + '/state'][m['grasp'] - lead], m['body'], xy, box)
            for cam, img in R.render().items():
                out['m1/%s/%d/%s' % (name, lead, cam)] = img
    print(name, info[name], flush=True)
np.savez_compressed(R.HERE / 'sim_px.npz', **out)
(R.HERE / 'match_px.json').write_text(json.dumps(info))
