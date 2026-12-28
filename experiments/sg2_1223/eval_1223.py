"""Grasp-pose error and hand error of one checkpoint on the held-out episodes, old (v5) and new (12-23) reported separately.

usage: eval_1223.py CHECKPOINT_DIR(pretrained_model) OUT_JSON [--v5-untrimmed]
Same measures as analysis/probe_grasp.py (GRASP_AHEAD=49) and analysis/probe_cm.py, with their helper functions:
  grasp_rad : mean |predicted - recorded| of the 7 left-arm joints at the grasp, asked 49 frames before it (seed 1234)
  cm asks   : g100 g80 g60 g49 (left hand, before the grasp), h20 h10 (right hand, before the handover); distance in cm between
              the mean of 8 draws and the recorded action (ACT is deterministic: 1 draw)
  *_average : the same error when always answering the mean pose of the training episodes
All models are asked on the same trimmed held-out set. --v5-untrimmed instead uses the original v5 set and its 8 held-out
episodes, to check this script against the earlier probe results.
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, __import__('os').path.expandvars('$FT_ROOT/analysis'))

import numpy as np

import probe_ckpt as P
import probe_cm as C
from fk_sg2 import tip_cm
from lerobot.datasets.lerobot_dataset import LeRobotDataset
from lerobot.policies.factory import make_pre_post_processors

FT = Path(__import__('os').path.expandvars('$FT_ROOT'))
HELD = FT / 'data_1223/lerobot/sg2_1223_heldout'
TRAIN = FT / 'data_1223/lerobot/sg2_1223_train'
V5 = FT / 'data_v5/lerobot/sg2_bin_v5_green'
ASKS = ['g100', 'g80', 'g60', 'g49', 'h20', 'h10']
GRASP_AHEAD = 49


def episode_info(state, action):
    """Grasp frame (left gripper closes), handover frame (right gripper closes later) and the arrays of one episode."""
    mid_left = (state[:, 7].min() + state[:, 7].max()) / 2
    rising = np.nonzero((state[:-1, 7] <= mid_left) & (state[1:, 7] > mid_left))[0]
    grasp = int(rising[0]) + 1 if len(rising) else None
    right_close = None
    if grasp is not None:
        mid_right = (state[:, 15].min() + state[:, 15].max()) / 2
        hit = np.nonzero((state[grasp:-1, 15] <= mid_right) & (state[grasp + 1:, 15] > mid_right))[0]
        right_close = int(hit[0]) + 1 + grasp if len(hit) else None
    return dict(state=state, action=action, grasp=grasp, right_close=right_close)


def load_info(root):
    import trim_plan as T
    return {e: episode_info(s, a) for e, (s, a) in T.load(root).items()}


def ask_frame(info, ep, name):
    return None if info[ep]['grasp'] is None else C.ask_frame(info, ep, name)


def main(path, out_json, v5_untrimmed=False):
    if v5_untrimmed:
        held_root = V5
        every = load_info(V5)
        train_info = {e: v for e, v in every.items() if e not in P.VAL}
        held_info = every
        groups = {'old': P.VAL}
    else:
        held_root = HELD
        held_info = load_info(HELD)
        train_info = load_info(TRAIN)
        groups = {'old': list(range(8)), 'new': list(range(8, 14))}

    policy = P.load_policy(path)
    pre, post = make_pre_post_processors(policy.config, pretrained_path=path)
    draws = 1 if policy.config.type == 'act' else 8
    data = LeRobotDataset('local/held', root=held_root, video_backend='pyav',
                          delta_timestamps={'action': [i / P.FPS for i in range(P.CHUNK)]})
    first = {}
    for i, ep in enumerate(data.hf_dataset['episode_index']):
        first.setdefault(int(ep), i)

    result = dict(checkpoint=str(path), draws=draws, groups={})
    for group, episodes in groups.items():
        out = {}
        for name in ASKS:
            side, arm = C.side_of(name), slice(0, 7) if name[0] == 'g' else slice(8, 15)
            step = C.STEP if name[0] == 'g' else int(name[1:])
            targets = [C.target_joints(train_info, e, name, f) for e in train_info
                       if (f := ask_frame(train_info, e, name)) is not None]
            mean_pose = np.mean(targets, axis=0)
            rows = {}
            for ep in episodes:
                frame = ask_frame(held_info, ep, name)
                if frame is None:
                    continue
                sample = data[first[ep] + frame]
                chunks = np.array([P.chunk(policy, pre, post, sample, seed=P.SEED + d) for d in range(draws)])
                target = C.target_joints(held_info, ep, name, frame)
                tip = tip_cm(side, chunks[:, step, arm]).mean(0)
                rows[ep] = dict(cm=float(np.linalg.norm(tip - tip_cm(side, target))),
                                cm_average=float(np.linalg.norm(tip_cm(side, mean_pose) - tip_cm(side, target))))
            out[name] = dict(n=len(rows), cm=float(np.mean([r['cm'] for r in rows.values()])) if rows else None,
                             cm_average=float(np.mean([r['cm_average'] for r in rows.values()])) if rows else None,
                             per_episode=rows)
        # grasp pose in joint space: the recorded STATE at the grasp frame, as analysis/grasp_pose.py
        pose = lambda info, e: info[e]['state'][info[e]['grasp'], 0:7]  # noqa: E731
        mean_grasp = np.mean([pose(train_info, e) for e in train_info if train_info[e]['grasp'] is not None], axis=0)
        errs, base = [], []
        for ep in episodes:
            if held_info[ep]['grasp'] is None:
                continue
            sample = data[first[ep] + max(0, held_info[ep]['grasp'] - GRASP_AHEAD)]
            pred = P.chunk(policy, pre, post, sample)[GRASP_AHEAD, 0:7]
            errs.append(float(np.abs(pred - pose(held_info, ep)).mean()))
            base.append(float(np.abs(mean_grasp - pose(held_info, ep)).mean()))
        out['grasp_rad'] = dict(n=len(errs), err=float(np.mean(errs)), average=float(np.mean(base)), per_episode=errs)
        result['groups'][group] = out
        print(group, 'grasp %.3f rad (average pose %.3f, n=%d) |' % (out['grasp_rad']['err'], out['grasp_rad']['average'], len(errs)),
              ' '.join('%s %s cm (n=%d)' % (a, 'na' if out[a]['cm'] is None else '%.1f' % out[a]['cm'], out[a]['n']) for a in ASKS),
              flush=True)
    Path(out_json).write_text(json.dumps(result, indent=1))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], '--v5-untrimmed' in sys.argv[3:])
