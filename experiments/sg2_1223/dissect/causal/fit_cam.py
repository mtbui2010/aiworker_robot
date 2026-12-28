"""Which cause explains the bottle offset? (sim python, no rendering)

A projection model of the sleeve (centre x, top row, width) for the head frame and the left-wrist frames; parameter groups
are fitted on TRAINING episodes and the pixel error is reported on HELD-OUT ones. writes fit_cam.json
"""
import itertools
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, __import__('os').path.expandvars('$WORK_ROOT/aiworker_robot/sim'))

import mujoco  # noqa: E402
import numpy as np  # noqa: E402
from scipy.optimize import least_squares  # noqa: E402
from scipy.spatial.transform import Rotation  # noqa: E402

from handover import replay  # noqa: E402
from handover.config import load_config  # noqa: E402
from handover.world import build_model  # noqa: E402

config = load_config(look='room')
model = build_model(config, config['task']['bottle_positions'][0], config['box']['nominal_pose'])
data = mujoco.MjData(model)
meas = json.loads((HERE / 'meas.json').read_text())
E = np.load(HERE / 'eps.npz')
CAMS = dict(head=config['cameras']['head_cam'], wrist_l=config['cameras']['wrist_l_cam'])
BODY = dict(head='head_link2', wrist_l='arm_l_link7')
TABLE_Z = config['table']['height_m']
GRASP = np.array(config['task']['grasp_point_link7'])
RING = np.linspace(0, 2 * np.pi, 48, endpoint=False)
GROUPS = dict(grasp=3, lag=1, wrist=7, head=7, bottle=2)
PRIOR = dict(grasp=[0.02] * 3, lag=[3.0], wrist=[0.008] * 3 + [0.05] * 3 + [8.0], head=[0.008] * 3 + [0.04] * 3 + [8.0],
             bottle=[0.0015, 0.005])


def body_pose(state, body, name):
    replay.set_robot(model, data, state, body)
    i = model.body(name).id
    return data.xpos[i].copy(), data.xmat[i].reshape(3, 3).copy()


def split(x, groups):
    out = {g: np.zeros(n) for g, n in GROUPS.items()}
    at = 0
    for g in groups:
        out[g], at = x[at:at + GROUPS[g]], at + GROUPS[g]
    return out


def camera(name, delta):
    c = CAMS[name]
    rot = np.array(c['rot_link']) @ Rotation.from_rotvec(delta[3:6]).as_matrix()
    return np.array(c['pos']) + delta[:3], rot, c['focal_px'] + delta[6], c['size']


def measure_model(points, body_pos, body_rot, name, delta):
    """(centre x, top row, width) in dataset pixels of the sleeve points, as the dataset image would show them."""
    pos, rot, f, size = camera(name, delta)
    local = (points - body_pos - body_rot @ pos) @ (body_rot @ rot)  # camera frame: x forward, y left, z up
    depth = np.maximum(local[:, 0], 0.03)
    u, v = size[0] / 2 - f * local[:, 1] / depth, size[1] / 2 - f * local[:, 2] / depth
    if name == 'head':
        x, y = u * 848 / 672, v * 480 / 376
    else:  # turned 90 degrees, then stretched to 480 x 640
        x, y = v * 480 / size[1], (size[0] - 1 - u) * 640 / size[0]
    return np.array([(x.min() + x.max()) / 2, y.min(), x.max() - x.min()])


def predict(name, view, p):
    ep = meas[name]
    pos, rot = body_pose(np.array(ep['grasp_state']), ep['body'], 'arm_l_link7')
    point = pos + rot @ (GRASP + p['grasp'])
    xy = point[:2] - 0.002 * rot[:2, 2] / np.linalg.norm(rot[:2, 2])
    radius = config['bottle']['shown_radius_m'] + p['bottle'][0]
    top = config['bottle']['body_height_m'] + p['bottle'][1]
    ring = xy + radius * np.c_[np.cos(RING), np.sin(RING)]
    points = np.vstack([np.c_[ring, np.full(len(ring), TABLE_Z + z)] for z in (0.0, top)])
    cam = view['cam']
    state = np.array(view['state'])
    if cam == 'wrist_l' and p['lag'][0] != 0:  # the image shows the arm `lag` frames before the state of its row
        all_states = E[name + '/state']
        t = np.clip(view['frame'] - p['lag'][0], 0, len(all_states) - 1)
        i = int(np.floor(t))
        state = all_states[i] + (t - i) * (all_states[min(i + 1, len(all_states) - 1)] - all_states[i])
    bpos, brot = body_pose(state, ep['body'], BODY[cam])
    return measure_model(points, bpos, brot, cam, p[cam if cam == 'head' else 'wrist'])


def views(split_name):
    return [(n, v) for n, ep in meas.items() if ep['split'] == split_name for v in ep['views']]


def detector_bias():
    """What the detector adds on a render whose geometry is known: measured on the baseline renders minus the model."""
    from measure_np import bottle
    sim = np.load(HERE / 'sim.npz')
    diff = dict(head=[], wrist_l=[])
    zero = split(np.zeros(0), [])
    for name, view in views('held'):
        key = 'm1/%s/%d/%s' % (name, view['lead'] if view['cam'] != 'head' else 49, view['cam'])
        if key in sim:
            found = bottle(sim[key])
            if found is not None:
                diff[view['cam']].append(found - predict(name, view, zero))
    return {k: np.median(v, 0) for k, v in diff.items()}


bias = detector_bias()
print('detector on renders minus model (x, top, width px):', {k: np.round(v, 1).tolist() for k, v in bias.items()})


def residuals(items, p):
    return np.array([predict(n, v, p) + bias[v['cam']] - v['px'] for n, v in items])


train, held = views('train'), views('held')


def report(p):
    r = residuals(held, p)
    row = {}
    for cam, lead in [('head', 0), ('wrist_l', 100), ('wrist_l', 75), ('wrist_l', 49), ('wrist_l', 30)]:
        sel = [i for i, (_, v) in enumerate(held) if v['cam'] == cam and v['lead'] == lead]
        row['%s@%d' % (cam, lead)] = float(np.median(np.hypot(r[sel, 0], r[sel, 1])))
    for cam in ('head', 'wrist_l'):
        sel = [i for i, (_, v) in enumerate(held) if v['cam'] == cam]
        row[cam + ' all'] = float(np.median(np.hypot(r[sel, 0], r[sel, 1])))
        row[cam + ' width'] = float(np.median(np.abs(r[sel, 2])))
    return row


def fit(groups):
    scale = np.array([v for g in groups for v in PRIOR[g]])

    def cost(x):
        return np.r_[(residuals(train, split(x, groups)) / [10.0, 10.0, 10.0]).ravel(), x / scale]

    sol = least_squares(cost, np.zeros(len(scale)), loss='soft_l1', x_scale=scale, diff_step=1e-4)
    return sol.x


def main():
    print('views train %d held %d' % (len(train), len(held)))
    results = {}
    choices = [[], ['grasp'], ['lag'], ['wrist'], ['head'], ['bottle'], ['wrist', 'head'], ['grasp', 'wrist'],
               ['wrist', 'head', 'bottle'], ['grasp', 'wrist', 'head', 'bottle'], list(GROUPS)]
    for groups in choices:
        x = fit(groups) if groups else np.zeros(0)
        row = report(split(x, groups))
        name = '+'.join(groups) or 'current'
        results[name] = dict(error=row, params={g: v.tolist() for g, v in split(x, groups).items() if g in groups})
        print('%-28s %s' % (name, ' '.join('%s %.0f' % kv for kv in row.items())), flush=True)
        print('      ', {g: np.round(v, 4).tolist() for g, v in results[name]['params'].items()}, flush=True)
    (HERE / 'fit_cam.json').write_text(json.dumps(results, indent=1))


if __name__ == '__main__':
    main()
