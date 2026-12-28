"""Probes 1 and 3: error per phase / joint / cm and the effect of swapping one input, on the 14 held-out episodes.

usage: probe_inputs.py RUN:STEP ...      writes dissect/inputs_<run>.json
Each variant of a sample shares the same noise draws, so a change comes from the swapped input only. The dataset has one task
string, so the text probe replaces it by other wordings instead of another episode's text.
"""
import json
import os
import sys
import time

import common as K
import numpy as np
import torch

import probe_ckpt as P
from lerobot.policies.factory import make_pre_post_processors

# name: (event, frames before it, chunk step read, arm)
MOMENTS = dict(reach=('grasp', 100, 49, 'l'), grasp=('grasp', 49, 49, 'l'),
               handover=('handover', 20, 20, 'r'), release=('release', 20, 20, 'r'))
ARM = dict(l=slice(0, 7), r=slice(8, 15))
TASK = 'bin the green bottle'
TEXTS = dict(task_para='put the green bottle in the bin', task_empty='', task_other='open the drawer')
DONOR_OFFSETS = (3, 8)
DRAWS = int(os.environ.get('DRAWS', 8))
BATCH = 16


def variants(samples, ep, donors, is_act):
    """[(name, donor index, observation dict, task)] for one episode; the first entry is the unchanged one."""
    own = {k: v for k, v in samples[ep].items() if k.startswith('observation.')}
    out = [('base', 0, own, TASK)]
    for n, other in enumerate(donors):
        theirs = samples[other]
        for cam in K.CAMS:
            out.append((cam, n, dict(own, **{'observation.images.' + cam: theirs['observation.images.' + cam]}), TASK))
        out.append(('state', n, dict(own, **{'observation.state': theirs['observation.state']}), TASK))
        cams = {'observation.images.' + c: theirs['observation.images.' + c] for c in K.CAMS}
        out.append(('all_cameras', n, dict(own, **cams), TASK))
    if not is_act:
        out += [(name, 0, own, text) for name, text in TEXTS.items()]
    return out


def predict(policy, pre, post, todo, noise):
    """(variants, draws, 50, 16) action chunks."""
    draws = 1 if noise is None else len(noise)
    rows = [(obs, task, d) for _, _, obs, task in todo for d in range(draws)]
    out = []
    for start in range(0, len(rows), BATCH):
        part = rows[start:start + BATCH]
        batch = {k: torch.stack([obs[k] for obs, _, _ in part]) for k in part[0][0]}
        batch['task'] = [task for _, task, _ in part]
        with torch.no_grad():
            batch = pre(batch)
            kwargs = {} if noise is None else dict(noise=noise[[d for _, _, d in part]])
            out.append(post(policy.predict_action_chunk(batch, **kwargs))[:, :50, :16].float().cpu().numpy())
    return np.concatenate(out).reshape(len(todo), draws, 50, 16)


def main(specs):
    info = K.episodes('held')
    train = K.episodes('train')
    frames = K.Frames('held')
    samples = {m: {e: frames(e, info[e][ev] - lead) for e in info if info[e][ev] is not None and info[e][ev] >= lead}
               for m, (ev, lead, _, _) in MOMENTS.items()}
    for spec in specs:
        run, step = spec.split(':')
        out_file = K.OUT / ('inputs_%s.json' % run)
        started = time.time()
        path = str(K.FT / 'sg2_1223/runs' / run / 'checkpoints' / step / 'pretrained_model')
        policy = P.load_policy(path)
        pre, post = make_pre_post_processors(policy.config, pretrained_path=path)
        is_act = policy.config.type == 'act'
        noise = None
        if not is_act:
            gen = torch.Generator().manual_seed(1234)
            noise = torch.randn((DRAWS, 50, policy.config.max_action_dim), generator=gen).to('cuda')
        result = {}
        for name, (event, lead, chunk_step, side) in MOMENTS.items():
            eps = sorted(samples[name])
            mean_pose = np.mean([v['action'][min(v[event] - lead + chunk_step, len(v['action']) - 1), ARM[side]]
                                 for v in train.values() if v[event] is not None and v[event] >= lead], axis=0)
            rows = {}
            for i, ep in enumerate(eps):
                donors = [eps[(i + k) % len(eps)] for k in DONOR_OFFSETS]
                todo = variants(samples[name], ep, donors, is_act)
                chunks = predict(policy, pre, post, todo, noise)
                action = info[ep]['action']
                target = action[min(info[ep][event] - lead + chunk_step, len(action) - 1), ARM[side]]
                tip_target = K.tip_cm(side, target)
                joints = chunks[:, :, chunk_step, ARM[side]]                    # (variants, draws, 7)
                tips = K.tip_cm(side, joints)                                   # (variants, draws, 3)
                base = chunks[0]
                swaps = {}
                for v, (vname, _, _, _) in enumerate(todo[1:], 1):
                    mean_tip = tips[v].mean(0)
                    swaps.setdefault(vname, []).append(dict(
                        moved_cm=float(np.linalg.norm(mean_tip - tips[0].mean(0))),
                        moved_rad=float(np.abs(chunks[v] - base).mean(0)[:, ARM[side]].mean()),
                        err_cm=float(np.linalg.norm(mean_tip - tip_target))))
                rows[ep] = dict(
                    cm=float(np.linalg.norm(tips[0].mean(0) - tip_target)),
                    cm_each_draw=[float(np.linalg.norm(t - tip_target)) for t in tips[0]],
                    cm_average=float(np.linalg.norm(K.tip_cm(side, mean_pose) - tip_target)),
                    joint_deg=np.degrees(joints[0].mean(0) - target).tolist(),
                    tip_error=(tips[0].mean(0) - tip_target).tolist(), tip_pred=tips[0].mean(0).tolist(),
                    swaps={k: {f: float(np.mean([r[f] for r in v])) for f in v[0]} for k, v in swaps.items()})
            result[name] = rows
            print(run, name, 'n=%d cm %.2f' % (len(rows), np.mean([r['cm'] for r in rows.values()])), flush=True)
        out_file.write_text(json.dumps(result))
        print(run, 'done in %.0f s' % (time.time() - started), flush=True)
        del policy
        torch.cuda.empty_cache()


if __name__ == '__main__':
    main(sys.argv[1:])
