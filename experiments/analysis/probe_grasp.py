"""Does the policy aim the LEFT arm at the bottle? Offline, at the right moment (40 frames before the grasp).

usage: probe_grasp.py CHECKPOINT_DIR(pretrained_model) OUT_JSON      (PROBE_VARIANT=coords|mask|both for the data variants)

The grasp frame and the 7 left-arm joint angles at the grasp come from analysis/grasp_pose.json (analysis/grasp_pose.py). From the
frame 40 steps before the grasp the policy predicts 50 steps, so step 40 of the chunk should be the grasp pose.
Reported (rad, mean absolute error over the 7 joints, 8 validation episodes unless stated):
  model: error of the predicted pose against the recorded grasp pose
  average: error of always predicting the mean grasp pose of the 51 train episodes (the "no bottle" baseline)
  line: error of the straight-line fit of the grasp pose on the bottle position (fit on train): what following the bottle gives
  floor: error of the recorded action chunk itself against the grasp pose (action and state differ a little)
  skill = 1 - mse(model) / mse(average); skill_line the same for the line fit
  train_model: the model's error on the 51 train episodes (a big gap to the validation error means memorising)
  edit: the bottle moved 60 px left and 60 px right in the head image (and the coordinates, for the coords variants):
    follow = predicted change of the grasp pose per px projected on the recorded slope (1 = as the demonstrations, 0 = ignores the bottle);
    removed = change of the predicted grasp pose when the bottle is painted out (rad), control = same for a control patch
"""
import json
import os
import sys
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, __import__('os').path.expandvars('$FT_ROOT/analysis'))
import probe_ckpt as P  # noqa: E402
import probe_object as O  # noqa: E402
from lerobot.datasets.lerobot_dataset import LeRobotDataset  # noqa: E402
from lerobot.policies.factory import make_pre_post_processors  # noqa: E402

AHEAD = int(os.environ.get('GRASP_AHEAD', 40))     # frames before the grasp at which the policy is asked (chunk step = AHEAD)
SHIFT_PX = 60
LEFT = slice(0, 7)


def mae(a, b):
    return float(np.abs(a - b).mean())


def main(path, out_json):
    grasp = json.loads((Path(__import__('os').path.expandvars('$FT_ROOT/analysis/out/grasp_pose.json'))).read_text())['episodes']
    # GRASP_TARGET=release: the pose where the bottle is let go over the box (58 of 59 episodes) instead of the grasp
    release = os.environ.get('GRASP_TARGET') == 'release'
    frame_key, pose_key = ('release_frame', 'release_pose') if release else ('frame', 'pose')
    eps = sorted(int(e) for e in grasp if grasp[e][frame_key] is not None)
    train = [e for e in eps if e not in P.VAL]
    VAL = [e for e in P.VAL if e in eps]                      # validation episodes that have the target frame
    pose = {e: np.array(grasp[str(e)][pose_key]) for e in eps}
    xy = {e: np.array(grasp[str(e)]['bottle']) for e in eps}
    design = np.c_[np.ones(len(train)), [xy[e] for e in train]]
    coef = np.linalg.lstsq(design, np.array([pose[e] for e in train]), rcond=None)[0]       # (3, 7)
    mean_pose = np.mean([pose[e] for e in train], axis=0)

    policy = P.load_policy(path)
    pre, post = make_pre_post_processors(policy.config, pretrained_path=path)
    data = LeRobotDataset('local/sg2_bin_v5_green', root=P.DATA, delta_timestamps={'action': [i / P.FPS for i in range(P.CHUNK)]})
    first = {}
    for i in range(len(data)):
        first.setdefault(int(data.hf_dataset[i]['episode_index']), i)
    has_coords = data.meta.features['observation.state']['shape'][0] == 18

    def sample_for(ep):
        return data[first[ep] + max(0, grasp[str(ep)][frame_key] - AHEAD)]

    pred, floor = {}, {}
    for ep in eps:
        s = sample_for(ep)
        pred[ep] = P.chunk(policy, pre, post, s)[AHEAD, LEFT]
        floor[ep] = s['action'][AHEAD, LEFT].numpy()

    def table(group):
        y = np.array([pose[e] for e in group])
        model, avg = np.array([pred[e] for e in group]), np.tile(mean_pose, (len(group), 1))
        line = np.c_[np.ones(len(group)), [xy[e] for e in group]] @ coef
        mse = lambda a: float(((a - y) ** 2).mean())  # noqa: E731
        recorded = np.array([floor[e] for e in group])         # the recorded ACTION at the same chunk step (its own floor is 0)
        return dict(model=mae(model, y), average=mae(avg, y), line=mae(line, y), floor=mae(recorded, y),
                    skill=1 - mse(model) / mse(avg), skill_line=1 - mse(line) / mse(avg),
                    action_err=mae(model, recorded), action_err_average=mae(avg, recorded),
                    per_episode_pose=[mae(model[i], y[i]) for i in range(len(group))],
                    per_episode_action=[mae(model[i], recorded[i]) for i in range(len(group))])

    result = dict(checkpoint=str(path), val=table(VAL), train=table(train))

    slope_x = coef[1]
    follow, removed, control = [], [], []
    for ep in VAL:
        s = sample_for(ep)
        head = O.to_image(s['observation.images.head'])

        def run(img, dx_norm=0.0):
            over = {}
            if has_coords and dx_norm:
                state = s['observation.state'].clone()
                state[16] += dx_norm
                over['observation.state'] = state
            return P.chunk(policy, pre, post, s, head_override=O.to_tensor(img), overrides=over)[AHEAD, LEFT]

        left = run(O.edit(head, 'shift', dx=-SHIFT_PX), -SHIFT_PX / 848)
        right = run(O.edit(head, 'shift', dx=SHIFT_PX), SHIFT_PX / 848)
        base = pred[ep]
        follow.append(float((right - left) / (2 * SHIFT_PX) @ slope_x / (slope_x @ slope_x)))
        removed.append(mae(run(O.edit(head, 'remove')), base))
        control.append(mae(run(O.edit(head, 'control')), base))
    # swap test: the joint state, or the three cameras, of the next validation episode (same phase of its own grasp)
    # replace this episode's; compared with the recorded difference of the two grasp poses
    swap_state, swap_cams, true_diff = [], [], []
    cams = [k for k in sample_for(VAL[0]) if k.startswith('observation.images.')]
    for n, ep in enumerate(VAL):
        other = VAL[(n + 1) % len(VAL)]
        s, s2 = sample_for(ep), sample_for(other)
        keys = [k for k in s2 if k == 'observation.state']
        by_state = P.chunk(policy, pre, post, s, overrides={k: s2[k] for k in keys})[AHEAD, LEFT]
        by_cams = P.chunk(policy, pre, post, s, overrides={k: s2[k] for k in cams})[AHEAD, LEFT]
        swap_state.append(mae(by_state, pred[ep]))
        swap_cams.append(mae(by_cams, pred[ep]))
        true_diff.append(mae(pose[ep], pose[other]))
    result['swap'] = dict(state=float(np.mean(swap_state)), cameras=float(np.mean(swap_cams)), true_diff=float(np.mean(true_diff)))
    result['edit'] = dict(follow=float(np.mean(follow)), follow_each=follow, removed=float(np.mean(removed)),
                          control=float(np.mean(control)), coords_shifted=bool(has_coords))
    Path(out_json).write_text(json.dumps(result, indent=1))
    v = result['val']
    sw = result['swap']
    print('swap: state %.3f cameras %.3f recorded pose difference %.3f' % (sw['state'], sw['cameras'], sw['true_diff']))
    print('%s | val err model %.3f avg %.3f line %.3f floor %.3f | skill %.2f (line %.2f) | train err %.3f | follow %.2f removed %.3f ctrl %.3f' % (
        path.split('runs/')[-1], v['model'], v['average'], v['line'], v['floor'], v['skill'], v['skill_line'],
        result['train']['model'], result['edit']['follow'], result['edit']['removed'], result['edit']['control']))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
