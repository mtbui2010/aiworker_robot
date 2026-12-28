"""Checks of the camera fit that do not use the fitted measure: the hand-picked landmarks, each day alone, a fixed focal."""
import json

import numpy as np

import fit_cam as F

landmarks = json.loads(open(__import__('os').path.expandvars('$WORK_ROOT/aiworker_robot/sim/handover/landmarks.json')).read())
fitted = json.loads((F.HERE / 'fit_cam.json').read_text())
params = {k: {g: np.array(v) for g, v in fitted[k]['params'].items()} for k in ('head', 'wrist')}


def day_rows(groups, day=None):
    """Held-out error when the fit sees only one day's training episodes."""
    keep = F.train
    if day:
        F.train = [(n, v) for n, v in keep if F.meas[n]['day'] == day]
    x = F.fit(groups)
    F.train = keep
    return x


for groups in (['head'], ['wrist']):
    for day in ('2026-12-18', '2026-12-23'):
        x = day_rows(groups, day)
        row = F.report(F.split(x, groups))
        cam = 'head' if groups == ['head'] else 'wrist_l'
        print('%s fitted on %s only: held %s all %.0f px | params %s' % (groups[0], day, cam, row[cam + ' all'], np.round(x, 4).tolist()))
F.PRIOR['wrist'][-1] = 1.5  # focal nearly fixed
x = F.fit(['wrist'])
print('wrist with the focal held: held %s | params %s' % ({k: round(v) for k, v in F.report(F.split(x, ['wrist'])).items()},
                                                          np.round(x, 4).tolist()))

# the hand-picked box corners (independent of the bottle detector): head camera, old against fitted
from handover.calibrate import Demos, box_world, project  # noqa: E402

demos = Demos(F.config)
size = F.config['room']['measured']['box_size_m']
poses = F.config['box']['calibration_poses']
for label, delta in (('current', np.zeros(7)), ('fitted', params['head']['head'])):
    pos, rot, f, wh = F.camera('head', delta)
    errors = []
    for ep, rows in landmarks['box_head'].items():
        world = box_world(rows, poses[ep], size, F.TABLE_Z)
        px = project(world, *demos.body(ep, 0.0, 'head_link2'), pos, rot, f, wh)
        errors += list(np.linalg.norm(px - np.array([r[3:5] for r in rows]), axis=1))
    print('head box corners (%d, at 672 px) %-8s median %.1f px' % (len(errors), label, np.median(errors)))
