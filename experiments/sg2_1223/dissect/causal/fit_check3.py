"""Hand-picked head landmarks (no colour detector): box corners with the box poses refitted, and the bottle points."""
import json

import numpy as np
from scipy.optimize import least_squares

import fit_cam as F
from handover.calibrate import Demos, box_world, project

marks = json.loads(open(__import__('os').path.expandvars('$WORK_ROOT/aiworker_robot/sim/handover/landmarks.json')).read())
fitted = json.loads((F.HERE / 'fit_cam.json').read_text())
head_delta = np.array(fitted['head']['params']['head'])
demos = Demos(F.config)
size = F.config['room']['measured']['box_size_m']
bottle = F.config['bottle']
top = bottle['body_height_m'] + bottle['neck_height_m'] + bottle['cap_height_m']
for label, delta in (('current', np.zeros(7)), ('fitted', head_delta)):
    pos, rot, f, wh = F.camera('head', delta)
    corners = []
    for ep, rows in marks['box_head'].items():
        body = demos.body(ep, 0.0, 'head_link2')
        picked = np.array([r[3:5] for r in rows])

        def error(p):
            return (project(box_world(rows, p, size, F.TABLE_Z), *body, pos, rot, f, wh) - picked).ravel()

        sol = least_squares(error, F.config['box']['calibration_poses'][ep], loss='soft_l1')
        corners += list(np.linalg.norm(sol.fun.reshape(-1, 2), axis=1))
    points = []
    for ep, (cu, cv_, bu, bv) in marks['bottle_head'].items():
        body = demos.body(ep, 0.0, 'head_link2')
        axis = demos.grasp_point(ep)[1]
        eye = body[0] + body[1] @ pos
        away = (axis - eye[:2]) / np.linalg.norm(axis - eye[:2])
        cap = project([*axis, F.TABLE_Z + top], *body, pos, rot, f, wh) - [cu, cv_]
        rim = project([*(axis - bottle['shown_radius_m'] * away), F.TABLE_Z], *body, pos, rot, f, wh) - [bu, bv]
        points += [cap, rim]
    points = np.array(points)
    print('%-8s box corners, poses refitted: median %.1f px | bottle cap and rim (%d): median %.1f px, mean %s (672 px image)' % (
        label, np.median(corners), len(points), np.median(np.linalg.norm(points, axis=1)), points.mean(0).round(1)))
