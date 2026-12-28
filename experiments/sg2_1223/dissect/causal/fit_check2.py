"""Two more checks (sim python, CPU render).

1. A constant world-xy offset between the arm model and the head camera, as the cause of the head offset.
2. Independent of the bottle: SIFT matches real - sim on the background of held-out left-wrist frames, old against fitted mount.
"""
import json
import sys

sys.path.insert(0, __import__('os').path.expandvars('$WORK_ROOT/aiworker_robot/sim'))
from handover import gl  # noqa: E402

gl.setup(False)
import cv2  # noqa: E402
import numpy as np  # noqa: E402

import fit_cam as F  # noqa: E402

# 1: world offset of the bottle place
F.GROUPS['shift'], F.PRIOR['shift'] = 2, [0.02, 0.02]
old_split, old_predict = F.split, F.predict
SHIFT = np.zeros(2)


def split(x, groups):
    p = old_split(x, groups)
    SHIFT[:] = p['shift']
    return p


def with_shift(points, *args):
    return old_measure(points + np.array([SHIFT[0], SHIFT[1], 0.0]), *args)


old_measure = F.measure_model
F.split, F.measure_model = split, with_shift
for groups in (['shift'], ['shift', 'wrist']):
    F.PRIOR['wrist'][-1] = 1.5
    x = F.fit(groups)
    p = split(x, groups)
    row = F.report(p)
    print('%-12s held %s | shift cm %s' % ('+'.join(groups), {k: round(v) for k, v in row.items()},
                                          np.round(100 * p['shift'], 1).tolist()))
    np.save(F.HERE / ('fit_%s.npy' % '_'.join(groups)), x)

# 2: background matches
import render as R  # noqa: E402

wrist = F.fit(['wrist'])
cam = R.model.camera('wrist_l_cam').id
pos0, quat0, fovy0 = R.model.cam_pos[cam].copy(), R.model.cam_quat[cam].copy(), R.model.cam_fovy[cam]


def use(delta):
    """Set the wrist camera of the render model to the config mount changed by delta."""
    import mujoco
    pos, rot, f, size = F.camera('wrist_l', delta)
    mat = np.stack([-rot[:, 1], rot[:, 2], -rot[:, 0]], 1)  # MuJoCo camera: x right, y up, z back
    quat = np.zeros(4)
    mujoco.mju_mat2Quat(quat, mat.ravel())
    R.model.cam_pos[cam], R.model.cam_quat[cam] = pos, quat
    R.model.cam_fovy[cam] = 2 * np.degrees(np.arctan(size[1] / 2 / f))


sift = cv2.SIFT_create(contrastThreshold=0.01)
matcher = cv2.BFMatcher()
rows = json.loads((R.HERE / 'match.json').read_text())
for label, delta in (('current', np.zeros(7)), ('fitted', wrist)):
    use(delta)
    for lead in (100, 75, 49):
        moves = []
        for name, row in rows.items():
            if str(lead) not in row['leads']:
                continue
            m = R.META[name]
            R.pose(R.E[name + '/state'][m['grasp'] - lead], m['body'], row['bottle'], row['box'])
            fake = R.render()['wrist_l']
            real = R.E['%s/%d/wrist_l' % (name, lead)]
            mask = np.zeros(real.shape[:2], np.uint8)
            mask[:450] = 255  # above the gripper
            a, da = sift.detectAndCompute(cv2.cvtColor(real, cv2.COLOR_RGB2GRAY), mask)
            b, db = sift.detectAndCompute(cv2.cvtColor(fake, cv2.COLOR_RGB2GRAY), mask)
            for pair in matcher.knnMatch(da, db, 2):
                if len(pair) == 2 and pair[0].distance < 0.8 * pair[1].distance:
                    d = np.subtract(b[pair[0].trainIdx].pt, a[pair[0].queryIdx].pt)
                    if np.linalg.norm(d) < 60:
                        moves.append(d)
        moves = np.array(moves)
        print('background %-7s lead %-3d matches %4d | median distance %.1f px | median shift %s' % (
            label, lead, len(moves), np.median(np.linalg.norm(moves, axis=1)), np.median(moves, 0).round(1)))
print('old cam', pos0, quat0, fovy0)
