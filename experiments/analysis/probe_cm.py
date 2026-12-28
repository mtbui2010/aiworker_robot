"""The ruler in centimetres: where does the policy put the gripper, early enough to tell "looks at the bottle" from "copies the joint state"?

usage: probe_cm.py CHECKPOINT_DIR(pretrained_model) OUT_PREFIX      env: CM_DRAWS (default 8, draws per validation ask), CM_QUICK=1 (2 episodes, 2 draws, no train)
Writes OUT_PREFIX.json (numbers and classes) and OUT_PREFIX.npz (every predicted chunk, shape (draws, 50, 16), key "<episode>_<ask>").

Asks (the policy gets the frames of that moment; the target is the recorded ACTION of the same chunk step, in cm of the gripper from the URDF):
  g100 g80 g60 g49  : the left hand, that many frames before the grasp; chunk step 49 (episodes whose grasp is earlier are skipped)
  h20  h10          : the right hand, that many frames before its gripper closes in the handover; chunk step 20 / 10
Per validation ask: bias = distance of the mean of the draws from the target, spread = mean distance of a draw from that mean, both in cm.
Baselines on the same target and the same episodes (fitted on train episodes): mean pose, stay, a line on the joint state, a line on the
bottle position, a line on both, the nearest train demo by bottle position, and (handover) a line on the arm's own state.
Class: where the bias falls between two baselines (bootstrap over the episodes): "near <good>", "near <bad>" or "undecided".
Swaps (grasp asks g100 and g49): head, both wrists, state or all cameras taken from the val episode with the farthest bottle;
  share = how far the predicted gripper moved toward the other episode's target (0 = not at all, 1 = fully).
Events (handover asks): in each predicted chunk, does the right gripper close and the left open later: ok_order, no_left_open, left_first, none.
"""
import json
import os
import sys
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

sys.path.insert(0, __import__('os').path.expandvars('$FT_ROOT/analysis'))
import probe_ckpt as P  # noqa: E402
from fk_sg2 import tip_cm  # noqa: E402
from lerobot.datasets.lerobot_dataset import LeRobotDataset  # noqa: E402
from lerobot.policies.factory import make_pre_post_processors  # noqa: E402

QUICK = bool(os.environ.get('CM_QUICK'))
DRAWS = 2 if QUICK else int(os.environ.get('CM_DRAWS', 8))
STEP = 49
GRASP_LEADS = (100, 80, 60, 49)
HAND_LEADS = (20, 10)
OUT = Path(__import__('os').path.expandvars('$FT_ROOT/analysis/out'))
RNG = np.random.default_rng(0)


def load_episodes():
    """State and action arrays per episode, the grasp and right-close frames and the bottle position."""
    table = pq.read_table(P.DATA / 'data/chunk-000/file-000.parquet', columns=['episode_index', 'observation.state', 'action'])
    episode = table['episode_index'].to_numpy()
    state, action = np.array(table['observation.state'].to_pylist()), np.array(table['action'].to_pylist())
    found = json.loads((OUT / 'grasp_pose.json').read_text())['episodes']
    info = {}
    for ep in sorted(int(e) for e in found):
        s, a = state[episode == ep][:, :16], action[episode == ep][:, :16]
        lg = found[str(ep)]['frame']
        mid = (s[:, 15].min() + s[:, 15].max()) / 2
        hit = np.nonzero((s[lg:-1, 15] <= mid) & (s[lg + 1:, 15] > mid))[0]
        info[ep] = dict(state=s, action=a, grasp=lg, right_close=(int(hit[0]) + 1 + lg) if len(hit) else None,
                        bottle=np.array(found[str(ep)]['bottle']))
    mids = [(action[:, i].min() + action[:, i].max()) / 2 for i in (7, 15)]
    return info, mids


def ask_frame(info, ep, name):
    """Frame at which the ask is made, or None when it does not exist for this episode."""
    lead = int(name[1:])
    anchor = info[ep]['grasp'] if name[0] == 'g' else info[ep]['right_close']
    if anchor is None or anchor - lead < 0:
        return None
    return anchor - lead


def target_joints(info, ep, name, frame):
    """Recorded action joints (7) of the hand that matters, at the chunk step of the ask."""
    step = STEP if name[0] == 'g' else int(name[1:])
    a = info[ep]['action']
    row = a[min(frame + step, len(a) - 1)]
    return row[0:7] if name[0] == 'g' else row[8:15]


def side_of(name):
    return 'l' if name[0] == 'g' else 'r'


def features(info, ep, frame, name, kind):
    s = info[ep]['state'][frame]
    if kind == 'state':
        return s
    if kind == 'arm':
        return s[0:7] if name[0] == 'g' else s[8:15]
    if kind == 'bottle':
        return info[ep]['bottle']
    return np.r_[s, info[ep]['bottle']]


def ridge_fit(x, y, lam=1e-2):
    mean, std = x.mean(0), x.std(0) + 1e-6
    z = np.c_[np.ones(len(x)), (x - mean) / std]
    penalty = lam * np.eye(z.shape[1])
    penalty[0, 0] = 0
    coef = np.linalg.solve(z.T @ z + penalty, z.T @ y)
    return lambda q: np.c_[np.ones(len(q)), (q - mean) / std] @ coef


def baselines(info, name, train, val, frames):
    """Per validation episode, the joints each baseline predicts for the ask `name`."""
    ys = np.array([target_joints(info, e, name, frames[e]) for e in train])
    out = {'mean': {e: ys.mean(0) for e in val}, 'stay': {}}
    for e in val:
        s = info[e]['state'][frames[e]]
        out['stay'][e] = s[0:7] if name[0] == 'g' else s[8:15]
    kinds = ['state', 'bottle', 'both'] + (['arm'] if name[0] == 'h' else [])
    for kind in kinds:
        fit = ridge_fit(np.array([features(info, e, frames[e], name, kind) for e in train]), ys)
        out['line_' + kind] = {e: fit(features(info, e, frames[e], name, kind)[None])[0] for e in val}
    nearest = {}
    for e in val:
        j = min(train, key=lambda t: np.linalg.norm(info[t]['bottle'] - info[e]['bottle']))
        nearest[e] = target_joints(info, j, name, frames[j])
    out['nearest_demo'] = nearest
    return out


def cm_error(side, joints, target):
    return float(np.linalg.norm(tip_cm(side, joints) - tip_cm(side, target)))


def bootstrap_class(e_model, e_good, e_bad, good_name, bad_name):
    """Position of the model between two baselines: 1 = as good as `good`, 0 = as bad as `bad` (paired bootstrap over episodes)."""
    m, g, b = (np.asarray(v, dtype=float) for v in (e_model, e_good, e_bad))
    if len(m) < 2 or (b - g).mean() <= 0.05:
        return dict(t=None, ci=None, cls='window closed')
    ts = []
    for _ in range(2000):
        i = RNG.integers(0, len(m), len(m))
        width = (b[i] - g[i]).mean()
        if width > 0.05:
            ts.append((b[i] - m[i]).mean() / width)
    lo, hi = np.percentile(ts, [2.5, 97.5])
    t = float((b - m).mean() / (b - g).mean())
    cls = 'near ' + good_name if lo > 0.5 else ('near ' + bad_name if hi < 0.5 else 'undecided')
    return dict(t=t, ci=[float(lo), float(hi)], cls=cls)


def classify(chunk, mids):
    """Event class of one chunk (50, 16): the right gripper closes (value above its middle), the left one opens (falls below it)."""
    right, left = chunk[:, 15] > mids[1], chunk[:, 7] > mids[0]
    r = int(np.argmax(right)) if right.any() else None
    opens = np.nonzero(~left)[0]
    l_open = int(opens[0]) if len(opens) and left.any() or (len(opens) and not left[0]) else None
    if r is not None and l_open is not None:
        return 'ok_order' if l_open > r else 'left_first'
    if r is not None:
        return 'no_left_open'
    return 'left_first' if l_open is not None else 'none'


def main(path, out_prefix):
    info, mids = load_episodes()
    val_all = [e for e in P.VAL if e in info]
    val_all = val_all[:2] if QUICK else val_all
    train_all = [] if QUICK else [e for e in info if e not in P.VAL]
    policy = P.load_policy(path)
    pre, post = make_pre_post_processors(policy.config, pretrained_path=path)
    data = LeRobotDataset('local/sg2_bin_v5_green', root=P.DATA, delta_timestamps={'action': [i / P.FPS for i in range(P.CHUNK)]})
    first = {}
    for i in range(len(data)):
        first.setdefault(int(data.hf_dataset[i]['episode_index']), i)

    def sample(ep, frame):
        return data[first[ep] + frame]

    stored, result = {}, dict(checkpoint=str(path), draws=DRAWS, asks={}, swaps={}, events={})
    for name in GRASP_LEADS + HAND_LEADS:
        name = ('g%d' if name in GRASP_LEADS else 'h%d') % name
        frames = {e: ask_frame(info, e, name) for e in val_all + train_all}
        val = [e for e in val_all if frames[e] is not None]
        train = [e for e in train_all if frames[e] is not None]
        if len(val) < 2:
            result['asks'][name] = dict(skipped='fewer than 2 validation episodes have this ask')
            continue
        side = side_of(name)
        step = STEP if name[0] == 'g' else int(name[1:])
        arm = slice(0, 7) if side == 'l' else slice(8, 15)
        model = {}
        for e in val + train:
            s = sample(e, frames[e])
            chunks = np.array([P.chunk(policy, pre, post, s, seed=P.SEED + d) for d in range(DRAWS if e in val else 1)])
            stored['%d_%s' % (e, name)] = chunks.astype(np.float32)
            model[e] = chunks
        fit_eps = [e for e in info if e not in P.VAL and frames_ok(info, e, name)]
        all_frames = {e: ask_frame(info, e, name) for e in fit_eps + val}
        base = baselines(info, name, fit_eps, val, all_frames)
        rows = {}
        for e in val:
            target = target_joints(info, e, name, frames[e])
            tips = tip_cm(side, model[e][:, step, arm])                     # (draws, 3)
            tip_t = tip_cm(side, target)
            mean_tip = tips.mean(0)
            rows[e] = dict(bias=float(np.linalg.norm(mean_tip - tip_t)), spread=float(np.linalg.norm(tips - mean_tip, axis=1).mean()),
                           **{k: cm_error(side, v[e], target) for k, v in base.items()})
        errs = {k: [rows[e][k] for e in val] for k in ('bias', 'spread') + tuple(base)}
        entry = dict(episodes=val, bias_cm=float(np.mean(errs['bias'])), spread_cm=float(np.mean(errs['spread'])),
                     baselines_cm={k: float(np.mean(errs[k])) for k in base}, per_episode=rows)
        if name[0] == 'g':
            entry['class'] = bootstrap_class(errs['bias'], errs['line_both'], errs['line_state'], 'bottle-aware', 'state-only')
        else:
            entry['class'] = bootstrap_class(errs['bias'], errs['line_arm'], errs['mean'], 'line on own state', 'mean pose')
        if train:
            entry['train_bias_cm'] = float(np.mean([np.linalg.norm(tip_cm(side, model[e][0, step, arm]) - tip_cm(side, target_joints(info, e, name, frames[e]))) for e in train]))
        result['asks'][name] = entry
        print('%-4s n=%d  model bias %.1f cm spread %.1f | mean %.1f stay %.1f state %.1f bottle %.1f both %.1f nearest %.1f | %s' % (
            name, len(val), entry['bias_cm'], entry['spread_cm'], *(entry['baselines_cm'][k] for k in ('mean', 'stay', 'line_state', 'line_bottle', 'line_both', 'nearest_demo')),
            entry['class']['cls']), flush=True)
        if name[0] == 'h':
            counts = {'model_val': {}, 'recorded_val': {}, 'mean_chunk': {}, 'stay': {}, 'nearest_demo': {}}
            recorded = {e: sample(e, frames[e])['action'][:P.CHUNK, :16].numpy() for e in val}
            fit_chunks = [sample(e, all_frames[e])['action'][:P.CHUNK, :16].numpy() for e in fit_eps[:20]]
            mean_chunk = np.mean(fit_chunks, axis=0)
            for e in val:
                near = min(fit_eps, key=lambda t: np.linalg.norm(info[t]['bottle'] - info[e]['bottle']))
                stay = np.tile(info[e]['state'][frames[e]], (P.CHUNK, 1))
                groups = {'model_val': [classify(c, mids) for c in model[e]], 'recorded_val': [classify(recorded[e], mids)],
                          'mean_chunk': [classify(mean_chunk, mids)], 'stay': [classify(stay, mids)],
                          'nearest_demo': [classify(sample(near, all_frames[near])['action'][:P.CHUNK, :16].numpy(), mids)]}
                for key, classes in groups.items():
                    for c in classes:
                        counts[key][c] = counts[key].get(c, 0) + 1
            result['events'][name] = counts
            print('     events', json.dumps(counts), flush=True)

    # swaps at the grasp asks g100 and g49: one input taken from the val episode with the farthest bottle
    for name in ('g100', 'g49'):
        entry = result['asks'].get(name)
        if not entry or 'skipped' in entry:
            continue
        val = entry['episodes']
        frames = {e: ask_frame(info, e, name) for e in val}
        shares = {k: [] for k in ('head', 'wrists', 'state', 'all_cameras')}
        moved = {k: [] for k in shares}
        for e in val:
            partner = max((o for o in val if o != e), key=lambda o: np.linalg.norm(info[o]['bottle'] - info[e]['bottle']))
            s, s2 = sample(e, frames[e]), sample(partner, frames[partner])
            cams = [k for k in s if k.startswith('observation.images.')]
            over = {'head': {k: s2[k] for k in cams if k.endswith('.head')}, 'wrists': {k: s2[k] for k in cams if not k.endswith('.head')},
                    'state': {'observation.state': s2['observation.state']}, 'all_cameras': {k: s2[k] for k in cams}}
            base_tip = tip_cm('l', P.chunk(policy, pre, post, s)[STEP, 0:7])
            direction = tip_cm('l', target_joints(info, partner, name, frames[partner])) - tip_cm('l', target_joints(info, e, name, frames[e]))
            for key, value in over.items():
                delta = tip_cm('l', P.chunk(policy, pre, post, s, overrides=value)[STEP, 0:7]) - base_tip
                shares[key].append(float(delta @ direction / (direction @ direction)))
                moved[key].append(float(np.linalg.norm(delta)))
        result['swaps'][name] = {k: dict(share=float(np.mean(v)), moved_cm=float(np.mean(moved[k]))) for k, v in shares.items()}
        print(name, 'swap share (moved cm):', {k: '%.2f (%.1f)' % (np.mean(v), np.mean(moved[k])) for k, v in shares.items()}, flush=True)

    Path(out_prefix + '.json').write_text(json.dumps(result, indent=1))
    np.savez_compressed(out_prefix + '.npz', **stored)


def frames_ok(info, ep, name):
    return ask_frame(info, ep, name) is not None


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
