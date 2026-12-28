"""M3 early in the reach (sim python): the M3 bottle places with the arm at the day's mean pose 100 frames before the grasp,
where the arm pose says nothing about the bottle. writes sim_m3b.npz and m3b.json
"""
import json

import numpy as np

import render as R

places = json.loads((R.HERE / 'places.json').read_text())
train = list(places['real_train'])
out, states = {}, {}
for day in places['days']:
    names = [n for n in train if R.META[n]['day'] == day and R.META[n]['grasp'] >= 100]
    state = np.mean([R.E[n + '/state'][R.META[n]['grasp'] - 100] for n in names], 0)
    states[day] = state.tolist()
    for i, xy in enumerate(places['inside'] + places['outside']):
        R.pose(state, places['days'][day]['body'], xy, R.config['box']['nominal_pose'])
        for cam, img in R.render().items():
            out['%s/%d/%s' % (day, i, cam)] = img
np.savez_compressed(R.HERE / 'sim_m3b.npz', **out)
(R.HERE / 'm3b.json').write_text(json.dumps(states))
print('rendered', len(out))
