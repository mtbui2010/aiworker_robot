"""M1 frames with the CANDIDATE camera mounts (head and left wrist fitted to the bottle on training episodes).

Only a sensitivity test: independent checks reject these mounts, so they are not put into the config. Room textures keep
the current mounts. writes sim_fit.npz (held-out frames; same bottle and box places as sim.npz)
"""
import json

import numpy as np

import render as R  # sets the CPU renderer before mujoco is imported
import mujoco
import fit_cam as F

fitted = json.loads((R.HERE / 'fit_cam.json').read_text())['wrist+head']['params']
for camera, name in (('head', 'head_cam'), ('wrist_l', 'wrist_l_cam')):
    pos, rot, f, size = F.camera(camera, np.array(fitted[camera if camera == 'head' else 'wrist']))
    index = R.model.camera(name).id
    quat = np.zeros(4)  # MuJoCo camera: x right, y up, z back
    mujoco.mju_mat2Quat(quat, np.stack([-rot[:, 1], rot[:, 2], -rot[:, 0]], 1).ravel())
    R.model.cam_pos[index], R.model.cam_quat[index] = pos, quat
    R.model.cam_fovy[index] = 2 * np.degrees(np.arctan(size[1] / 2 / f))

rows = json.loads((R.HERE / 'match.json').read_text())
out = {}
for name, row in rows.items():
    m = R.META[name]
    for lead in (100, 75, 49):
        if str(lead) in row['leads']:
            R.pose(R.E[name + '/state'][m['grasp'] - lead], m['body'], row['bottle'], row['box'])
            for cam, img in R.render().items():
                out['m1/%s/%d/%s' % (name, lead, cam)] = img
np.savez_compressed(R.HERE / 'sim_fit.npz', **out)
print('rendered', len(out))
