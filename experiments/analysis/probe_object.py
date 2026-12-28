"""Offline tests of whether a policy FOLLOWS the bottle or replays a remembered path (no robot, no vlaserve).

usage: probe_object.py CHECKPOINT_DIR(pretrained_model) OUT_JSON

All tests use the first frame of each episode (arms at home, the bottle seen by the head camera) and the "reach pose" = the mean of
action steps 40-49 of the predicted 50-step chunk. The bottle position (x, y in the 848x480 head image) comes from
analysis/out/bottle_map.json.

Test 3, "regress": how well does the reach pose follow the bottle position?
  mse_model: error of the policy against the recorded reach pose; mse_mean: error of always predicting the mean recorded pose
  (the remembered average path); mse_lin: error of the best straight-line fit of the recorded pose on the bottle position
  (what a policy that fully follows the bottle could reach). skill = 1 - mse_model / mse_mean (0 = no better than the average path,
  1 = perfect); skill_lin is the same for the linear fit. Reported for the 51 train episodes (in sample) and the 8 validation ones.
Test 2, "edit": the head image is edited around the bottle only (other things unchanged):
  removed: the bottle painted out, effect = mean |change| of the chunk (rad); control: a same-size patch of table pasted elsewhere
  (any-edit effect); shift: the bottle moved 60 px left and right, follow = (predicted change of the reach pose per px) projected on
  the recorded change per px (1 = moves like the demonstrations, 0 = ignores the bottle).
Test 4, "neighbour": for validation episodes at 3 moments, the distance of the policy chunk to the recorded chunk of the train episode
  with the nearest bottle (d_near), the farthest bottle (d_far), the mean of all train chunks (d_mean) and its own recording (d_true).
  A policy that follows the bottle has d_near close to d_true and d_far clearly larger; one that replays the average path has
  d_near about d_far about d_mean.
"""
import json
import sys
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageFilter

sys.path.insert(0, __import__('os').path.expandvars('$FT_ROOT/analysis'))
import probe_ckpt as P  # noqa: E402
from lerobot.datasets.lerobot_dataset import LeRobotDataset  # noqa: E402
from lerobot.policies.factory import make_pre_post_processors  # noqa: E402

OUT = Path(__import__('os').path.expandvars('$FT_ROOT/analysis/out'))
REACH = slice(40, 50)
SHIFT_PX = 60
MOMENTS = (0.0, 1 / 3, 2 / 3)


def bottle_mask(img):
    """Boolean mask of the bottle: green pixels near the densest cluster, dilated, plus a strip above for the cap."""
    r, g, b = (img[..., i].astype(int) for i in range(3))
    mask = (g > r + 25) & (g > b + 5) & (g > 60)
    ys, xs = np.nonzero(mask)
    cx, cy = np.median(xs), np.median(ys)
    keep = np.zeros_like(mask)
    sel = (abs(xs - cx) < 60) & (abs(ys - cy) < 60)
    keep[ys[sel], xs[sel]] = True
    for k in (5, 10, 15, 20, 25):          # the cap is brown: extend the mask upwards
        keep[:-k] |= keep[k:]
    big = Image.fromarray(keep.astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(15))
    return np.asarray(big) > 0


def ring_colour(img, mask):
    """Median colour of the pixels just outside the mask (the table around the bottle)."""
    wide = np.asarray(Image.fromarray(mask.astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(41))) > 0
    ring = wide & ~mask
    return np.median(img[ring], axis=0).astype(np.uint8)


def edit(img, kind, dx=0, dy=0):
    """The head image (HWC uint8) with the bottle removed, moved by (dx, dy), or a control patch pasted elsewhere."""
    mask = bottle_mask(img)
    ys, xs = np.nonzero(mask)
    out = img.copy()
    colour = ring_colour(img, mask)
    if kind == 'control':
        # a patch of table colour of the same size, pasted 150 px to the right of the bottle (the bottle itself stays)
        ny, nx = np.clip(ys, 0, img.shape[0] - 1), xs + 150
        ok = nx < img.shape[1]
        out[ny[ok], nx[ok]] = colour
        return out
    out[mask] = colour
    if kind == 'shift':
        ny, nx = ys + dy, xs + dx
        ok = (ny >= 0) & (ny < img.shape[0]) & (nx >= 0) & (nx < img.shape[1])
        out[ny[ok], nx[ok]] = img[ys[ok], xs[ok]]
    return out


def to_tensor(img):
    return torch.from_numpy(img).permute(2, 0, 1).float() / 255.0


def to_image(tensor):
    return (tensor.permute(1, 2, 0).numpy() * 255).round().astype(np.uint8)


def reach(chunk):
    return chunk[REACH].mean(axis=0)


def fit_line(xy, y):
    """Least squares y ~ 1 + x + y on (n, 2) positions; returns the (3, joints) coefficients."""
    design = np.c_[np.ones(len(xy)), xy]
    return np.linalg.lstsq(design, y, rcond=None)[0]


def main(path, out_json):
    policy = P.load_policy(path)
    pre, post = make_pre_post_processors(policy.config, pretrained_path=path)
    data = LeRobotDataset('local/sg2_bin_v5_green', root=P.DATA,
                          delta_timestamps={'action': [i / P.FPS for i in range(P.CHUNK)]})
    bottle = {r['ep']: r['blob'][:2] for r in json.loads((OUT / 'bottle_map.json').read_text())['rows']}
    span = {}
    for i in range(len(data)):
        ep = int(data.hf_dataset[i]['episode_index'])
        span.setdefault(ep, [i, i])[1] = i
    train = [e for e in sorted(span) if e not in P.VAL]

    def sample_at(ep, moment):
        first, last = span[ep]
        return data[first + int(moment * (last - first - P.CHUNK))]

    # ----- test 3: the reach pose against the bottle position, in sample and held out
    first_samples = {ep: sample_at(ep, 0.0) for ep in sorted(span)}
    gt_reach = {ep: reach(first_samples[ep]['action'][:P.CHUNK, :16].numpy()) for ep in span}
    pred_chunk = {ep: P.chunk(policy, pre, post, first_samples[ep]) for ep in span}
    pred_reach = {ep: reach(pred_chunk[ep]) for ep in span}
    xy = {ep: np.array(bottle[ep]) for ep in span}
    coef = fit_line(np.array([xy[e] for e in train]), np.array([gt_reach[e] for e in train]))
    mean_pose = np.mean([gt_reach[e] for e in train], axis=0)

    def scores(eps):
        gt = np.array([gt_reach[e] for e in eps])
        mse = lambda a: float(np.mean((a - gt) ** 2))  # noqa: E731
        lin = np.c_[np.ones(len(eps)), np.array([xy[e] for e in eps])] @ coef
        m_model, m_mean, m_lin = mse(np.array([pred_reach[e] for e in eps])), mse(np.tile(mean_pose, (len(eps), 1))), mse(lin)
        return dict(n=len(eps), mse_model=m_model, mse_mean=m_mean, mse_lin=m_lin,
                    skill=1 - m_model / m_mean, skill_lin=1 - m_lin / m_mean)

    regress = dict(train=scores(train), val=scores(P.VAL))

    # ----- test 2: edits of the bottle in the head image of the validation episodes (arms at home)
    slope_x = coef[1]                                   # recorded change of the reach pose per px of bottle x (16 joints)
    rem, ctl, follow = [], [], []
    for ep in P.VAL:
        s = first_samples[ep]
        head = to_image(s['observation.images.head'])
        base = pred_chunk[ep]
        removed = P.chunk(policy, pre, post, s, head_override=to_tensor(edit(head, 'remove')))
        control = P.chunk(policy, pre, post, s, head_override=to_tensor(edit(head, 'control')))
        left = P.chunk(policy, pre, post, s, head_override=to_tensor(edit(head, 'shift', dx=-SHIFT_PX)))
        right = P.chunk(policy, pre, post, s, head_override=to_tensor(edit(head, 'shift', dx=SHIFT_PX)))
        rem.append(float(np.abs(removed - base).mean()))
        ctl.append(float(np.abs(control - base).mean()))
        change_per_px = (reach(right) - reach(left)) / (2 * SHIFT_PX)
        follow.append(float(change_per_px @ slope_x / (slope_x @ slope_x)))
    edit_res = dict(removed_effect=float(np.mean(rem)), control_effect=float(np.mean(ctl)),
                    shift_follow=float(np.mean(follow)), shift_follow_each=follow)

    # ----- test 4: distance to the recorded chunks of the nearest and the farthest train bottle
    rows = []
    for ep in P.VAL:
        dist = {e: float(np.linalg.norm(xy[e] - xy[ep])) for e in train}
        near, far = min(dist, key=dist.get), max(dist, key=dist.get)
        for m in MOMENTS:
            s = sample_at(ep, m)
            pred = P.chunk(policy, pre, post, s)
            gt = lambda e: sample_at(e, m)['action'][:P.CHUNK, :16].numpy()  # noqa: E731
            mean_chunk = np.mean([gt(e) for e in train[::5]], axis=0)       # every 5th train episode: enough for the mean path
            d = lambda a: float(np.abs(pred - a).mean())                     # noqa: E731
            rows.append(dict(ep=ep, moment=round(m, 2), d_true=d(gt(ep)), d_near=d(gt(near)), d_far=d(gt(far)),
                             d_mean=d(mean_chunk), near_px=dist[near], far_px=dist[far]))
    neighbour = {k: float(np.mean([r[k] for r in rows])) for k in ('d_true', 'd_near', 'd_far', 'd_mean')}

    result = dict(checkpoint=str(path), regress=regress, edit=edit_res, neighbour=neighbour, neighbour_rows=rows)
    Path(out_json).write_text(json.dumps(result, indent=1))
    print('%s | skill train %.2f val %.2f (linear %.2f) | removed %.4f control %.4f shift_follow %.2f | near %.4f far %.4f mean %.4f true %.4f' % (
        path.split('runs/')[-1], regress['train']['skill'], regress['val']['skill'], regress['val']['skill_lin'],
        edit_res['removed_effect'], edit_res['control_effect'], edit_res['shift_follow'],
        neighbour['d_near'], neighbour['d_far'], neighbour['d_mean'], neighbour['d_true']))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
