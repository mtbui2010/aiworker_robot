"""Images for T2 (sim, arm pose against bottle place) and T3 (real held-out images with one thing hidden).

sim python, CPU render only. writes t2.npz, t2.json, t3.npz, t3.json, t3_check.jpg
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
OUT = Path(__file__).resolve().parent
CAUSAL = OUT.parent / 'causal'
sys.path.insert(0, str(CAUSAL))
sys.path.insert(0, __import__('os').path.expandvars('$WORK_ROOT/aiworker_robot/sim'))

from handover import gl  # noqa: E402

gl.setup(False)
from handover import textures  # noqa: E402

_build = textures.build


def _local_build(config):
    textures.CACHE = OUT / 'assets'  # keep every write inside this folder
    return _build(config)


textures.build = _local_build

import cv2  # noqa: E402
import mujoco  # noqa: E402
import numpy as np  # noqa: E402

import render as R  # noqa: E402  (the causal study's scene and renderer)

LEADS = (100, 49, 30)
PAIRS_PER_DAY = 7
E, META = R.E, R.META
places = json.loads((CAUSAL / 'places.json').read_text())
match = json.loads((CAUSAL / 'match.json').read_text())
bottle = {n: np.array(v) for n, v in places['real_train'].items()}


def pairs():
    rng = np.random.default_rng(7)
    out = []
    for day in places['days']:
        names = [n for n in bottle if META[n]['day'] == day and META[n]['grasp'] >= 100]
        cand = [(a, b) for i, a in enumerate(names) for b in names[i + 1:]
                if 0.06 <= np.linalg.norm(bottle[a] - bottle[b]) <= 0.15]
        used, got = set(), []
        for k in rng.permutation(len(cand)):
            a, b = cand[k]
            if a in used or b in used:
                continue
            used |= {a, b}
            got.append(dict(day=day, a=a, b=b, cm=float(100 * np.linalg.norm(bottle[a] - bottle[b]))))
            if len(got) == PAIRS_PER_DAY:
                break
        out += got
    return out


def t2():
    chosen, images = pairs(), {}
    starts = {}
    for day in places['days']:
        names = [n for n in bottle if META[n]['day'] == day]
        starts[day] = np.mean([E[n + '/state'][0] for n in names], 0)
    for p, pair in enumerate(chosen):
        arms = {(x, lead): (E[pair[x] + '/state'][META[pair[x]]['grasp'] - lead], META[pair[x]]['body'])
                for x in 'ab' for lead in LEADS}
        arms.update({(x, 'start'): (starts[pair['day']], places['days'][pair['day']]['body']) for x in 's'})
        for (arm, lead), (state, body) in arms.items():
            for b in 'ab':
                R.pose(state, body, bottle[pair[b]], R.config['box']['nominal_pose'])
                key = '%d/%s/%s/%s' % (p, lead, arm, b)
                images[key + '/state'] = state
                for cam, img in R.render().items():
                    images[key + '/' + cam] = img
        print('t2 pair', p, flush=True)
    np.savez_compressed(OUT / 't2.npz', **images)
    (OUT / 't2.json').write_text(json.dumps(dict(pairs=chosen, leads=LEADS)))


def segmentation():
    """Robot and table pixels of the head view in the current scene, in the dataset's image size."""
    width, height = R.config['cameras']['head_cam']['size']
    with mujoco.Renderer(R.model, height=height, width=width) as renderer:
        renderer.enable_segmentation_rendering()
        renderer.update_scene(R.data, camera='head_cam', scene_option=R.view_option('head_cam'))
        seg = renderer.render()[..., 0]
    bodies = [R.model.body(R.model.geom_bodyid[g]).name for g in range(R.model.ngeom)]
    names = [R.model.geom(g).name for g in range(R.model.ngeom)]
    robot = [g for g in range(R.model.ngeom) if bodies[g].startswith(('arm_', 'gripper_', 'camera_', 'end_effector'))]
    table = [g for g in range(R.model.ngeom) if 'table' in names[g] or 'table' in bodies[g] or names[g].startswith('top_')]
    return tuple(cv2.resize(np.isin(seg, ids).astype(np.uint8), (848, 480), interpolation=cv2.INTER_NEAREST) > 0
                 for ids in (robot, table))


def bottle_mask(img):
    r, g, b = (img[..., i].astype(int) for i in range(3))
    green = (g > r + 25) & (g > b + 5) & (g > 60)
    ys, xs = np.nonzero(green)
    near = (abs(xs - np.median(xs)) < 60) & (abs(ys - np.median(ys)) < 60)
    mask = np.zeros_like(green)
    mask[ys[near], xs[near]] = True
    for k in (5, 10, 15, 20, 25):
        mask[:-k] |= mask[k:]
    return cv2.dilate(mask.astype(np.uint8), np.ones((15, 15), np.uint8)) > 0


def moved_mask(mask, wanted, avoid):
    """The same shape translated so it lands mostly on `wanted` pixels and off `avoid`; returns (mask, share kept)."""
    ys, xs = np.nonzero(mask)
    best = None
    for dy in range(-240, 241, 16):
        for dx in range(-640, 641, 16):
            ny, nx = ys + dy, xs + dx
            ok = (ny >= 0) & (ny < 480) & (nx >= 0) & (nx < 848)
            if ok.mean() < 0.8:
                continue
            good = (wanted[ny[ok], nx[ok]] & ~avoid[ny[ok], nx[ok]]).sum() / len(ys)
            # among equally good places take the nearest one
            score = good - 1e-5 * np.hypot(dx, dy)
            if best is None or score > best[0]:
                best = (score, good, ny[ok], nx[ok])
    out = np.zeros_like(mask)
    out[best[2], best[3]] = True
    return out, float(best[1])


def grey(img, mask):
    out = img.copy()
    out[mask] = 128
    return out


def inpaint(img, mask):
    return cv2.inpaint(img, mask.astype(np.uint8) * 255, 5, cv2.INPAINT_TELEA)


def t3():
    images, info, sheet = {}, {}, []
    for name in [n for n, m in META.items() if m['split'] == 'held']:
        m = META[name]
        real = {c: E['%s/49/%s' % (name, c)] for c in ('head', 'wrist_l', 'wrist_r')}
        head = real['head']
        R.pose(E[name + '/state'][m['grasp'] - 49], m['body'], match[name]['bottle'], match[name]['box'])
        robot, table = segmentation()
        robot = cv2.dilate(robot.astype(np.uint8), np.ones((11, 11), np.uint8)) > 0
        b = bottle_mask(head)
        ys, xs = np.nonzero(b)
        yy, xx = np.mgrid[:480, :848]
        disk = np.hypot(xx - xs.mean(), yy - ys.mean()) < 110
        ring = disk & table & ~b & ~robot
        background = ~table & ~robot & ~b
        bottle_ctrl, k1 = moved_mask(b, table, robot | b)
        arm_ctrl, k2 = moved_mask(robot, np.ones_like(robot), robot | b)
        ring_ctrl, k3 = moved_mask(ring, table, robot | b | disk)
        edits = dict(none=head, bottle=inpaint(head, b), bottle_ctrl=inpaint(head, bottle_ctrl),
                     arm=grey(head, robot & ~b), arm_ctrl=grey(head, arm_ctrl & ~b & ~robot),
                     ring=grey(head, ring), ring_ctrl=grey(head, ring_ctrl),
                     table=grey(head, table & ~b & ~robot), background=grey(head, background))
        for edit, img in edits.items():
            images['%s/%s/head' % (name, edit)] = img
        for cam in real:
            images['%s/none/%s' % (name, cam)] = real[cam]
            images['%s/grey_%s/%s' % (name, cam, cam)] = np.full_like(real[cam], 128)
        info[name] = dict(bottle_px=[float(xs.mean()), float(ys.mean())], share_kept=dict(bottle=k1, arm=k2, ring=k3),
                          area=dict(bottle=float(b.mean()), arm=float((robot & ~b).mean()),
                                    arm_ctrl=float((arm_ctrl & ~b & ~robot).mean()), ring=float(ring.mean()),
                                    ring_ctrl=float(ring_ctrl.mean()), table=float((table & ~b & ~robot).mean()),
                                    background=float(background.mean())))
        row = [cv2.resize(edits[k], (283, 160)) for k in edits]
        row = np.hstack(row)
        cv2.putText(row, name, (4, 14), 0, 0.5, (255, 0, 0), 1)
        sheet.append(row)
        print('t3', name, flush=True)
    np.savez_compressed(OUT / 't3.npz', **images)
    (OUT / 't3.json').write_text(json.dumps(info))
    cv2.imwrite(str(OUT / 't3_check.jpg'), cv2.cvtColor(np.vstack(sheet), cv2.COLOR_RGB2BGR))


if __name__ == '__main__':
    t3()
    t2()
    R.cameras.close()
