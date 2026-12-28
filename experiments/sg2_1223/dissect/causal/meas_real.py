"""Where the bottle is in the real frames (head at the start, left wrist at 100, 75, 49 and 30 frames before the grasp).

Numbers only, for train and held-out episodes: meas.json with [centre x, sleeve top, width] per frame, the joints and body.
"""
import json
import sys

from analyze_lib import E, HERE, META  # sets the import path for common
import common as K
from measure import bottle

out = {}
for split in ('train', 'held'):
    frames = K.Frames(split)
    for name, m in META.items():
        if m['split'] != split or m['grasp'] is None:
            continue
        state = E[name + '/state']
        views = []
        for cam, index in [('head', 0)] + [('wrist_l', m['grasp'] - lead) for lead in (100, 75, 49, 30)]:
            if index < 0:
                continue
            img = (frames(m['ep'], index)['observation.images.' + cam] * 255).round().byte().permute(1, 2, 0).numpy()
            found = bottle(img)
            if found is not None:
                views.append(dict(cam=cam, frame=index, lead=m['grasp'] - index if cam != 'head' else 0,
                                  px=found.tolist(), state=state[index].tolist()))
        out[name] = dict(split=split, day=m['day'], body=m['body'], grasp_state=state[min(m['grasp'] + 3, len(state) - 1)].tolist(),
                         views=views)
    print(split, flush=True)
(HERE / 'meas.json').write_text(json.dumps(out))
sys.stdout.write('episodes %d, views %d\n' % (len(out), sum(len(v['views']) for v in out.values())))
