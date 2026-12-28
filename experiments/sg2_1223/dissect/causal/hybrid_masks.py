"""Part masks of the M1 sim frames (sim python, CPU): bottle, arm and gripper, box, in the dataset image format.

writes masks.npz (held-out episodes, 100 and 49 frames before the grasp; same scenes as sim.npz)
"""
import json

import numpy as np

import render as R  # sets the CPU renderer before mujoco is imported

PARTS = dict(bottle=lambda body: body == R.BOTTLE, box=lambda body: body == R.BOX,
             arm=lambda body: body.startswith(('arm_', 'gripper_', 'camera_')))


def masks():
    """{camera: {part: bool mask}} of the current pose."""
    model, out = R.model, {}
    bodies = [model.body(model.geom_bodyid[g]).name for g in range(model.ngeom)]
    for cam, name in R.CAM_OF.items():
        width, height = R.config['cameras'][name]['size']
        with R.mujoco.Renderer(model, height=height, width=width) as renderer:
            renderer.enable_segmentation_rendering()
            renderer.update_scene(R.data, camera=name, scene_option=R.view_option(name))
            seg = renderer.render()[..., 0]
        out[cam] = {}
        for part, wanted in PARTS.items():
            mask = np.isin(seg, [g for g, body in enumerate(bodies) if wanted(body)]).astype(np.uint8)
            if cam != 'head':
                mask = np.ascontiguousarray(np.rot90(mask, k=1))
            out[cam][part] = R.cv2.resize(mask, R.SIZE[cam], interpolation=R.cv2.INTER_NEAREST).astype(bool)
    return out


rows = json.loads((R.HERE / 'match.json').read_text())
out = {}
for name, row in rows.items():
    m = R.META[name]
    for lead in (100, 49):
        if str(lead) in row['leads']:
            R.pose(R.E[name + '/state'][m['grasp'] - lead], m['body'], row['bottle'], row['box'])
            for cam, parts in masks().items():
                for part, mask in parts.items():
                    out['%s/%d/%s/%s' % (name, lead, cam, part)] = mask
np.savez_compressed(R.HERE / 'masks.npz', **out)
print('masks', len(out))
