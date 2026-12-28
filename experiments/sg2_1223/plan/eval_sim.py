"""g49 hand error (cm, as eval_1223.py measures it) of a sim-only checkpoint on sim episodes.

usage: eval_sim.py CHECKPOINT_DIR N_PLACES OUT_JSON
  held, far50, outside : the held-out groups of plan/simonly_episodes.json (see build_simonly.py)
  train50 : the 50 training episodes every size contains
  average : a group's error when always answering the mean pose of the N training episodes
A checkpoint with vision adapters is loaded and verified through eval_lora.py.
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
PLAN = Path(__file__).resolve().parent
sys.path.insert(0, str(PLAN))
sys.path.insert(0, str(PLAN.parent))

import numpy as np
from safetensors import safe_open

import eval_1223 as E

SET = PLAN / 'data/sg2_sim_all'
DRAWS = 8
NAMES = ['held', 'far50', 'outside']


def main(path, size, out_json):
    with safe_open(str(Path(path) / 'model.safetensors'), framework='pt') as file:
        adapters = any(k.startswith('vision_lora.') for k in file.keys())
    if adapters:
        import eval_lora  # noqa: F401  (attaches the adapters and checks they are loaded)
    lists = json.loads((PLAN / 'simonly_episodes.json').read_text())
    groups = dict({g: lists[g] for g in NAMES if g in lists}, train50=lists['subsets']['50'])
    info = E.load_info(SET)
    policy = E.P.load_policy(path)
    pre, post = E.make_pre_post_processors(policy.config, pretrained_path=path)
    episodes = sorted({e for group in groups.values() for e in group})
    data = E.LeRobotDataset('local/sim_all', root=SET, episodes=episodes, video_backend='pyav',
                            delta_timestamps={'action': [i / E.P.FPS for i in range(E.P.CHUNK)]})
    first = {}
    for i, episode in enumerate(data.hf_dataset['episode_index']):
        first.setdefault(int(episode), i)
    targets = [E.C.target_joints(info, e, 'g49', f) for e in lists['subsets'][size]
               if (f := E.ask_frame(info, e, 'g49')) is not None]
    mean_pose = np.mean(targets, axis=0)
    result = dict(checkpoint=str(path), places=int(size), lora=adapters, nearest_cm=lists.get('nearest_cm', {}).get(size, {}))
    for group, chosen in groups.items():
        errors, constant = {}, []
        for episode in chosen:
            frame = E.ask_frame(info, episode, 'g49')
            if frame is None:
                continue
            sample = data[first[episode] + frame]
            chunks = np.array([E.P.chunk(policy, pre, post, sample, seed=E.P.SEED + d) for d in range(DRAWS)])
            target = E.tip_cm('l', E.C.target_joints(info, episode, 'g49', frame))
            errors[episode] = float(np.linalg.norm(E.tip_cm('l', chunks[:, E.C.STEP, 0:7]).mean(0) - target))
            constant.append(float(np.linalg.norm(E.tip_cm('l', mean_pose) - target)))
        result[group] = dict(n=len(errors), g49_cm=float(np.mean(list(errors.values()))),
                             median_cm=float(np.median(list(errors.values()))), average_cm=float(np.mean(constant)),
                             per_episode=errors)
    Path(out_json).write_text(json.dumps(result, indent=1))
    parts = ['%s %.2f cm (n=%d, constant %.2f, nearest %s cm)'
             % (g, result[g]['g49_cm'], result[g]['n'], result[g]['average_cm'], result['nearest_cm'].get(g, ['?'])[0])
             for g in NAMES if g in result]
    print('sim g49: %s places%s | %s | training %.2f cm (n=%d)'
          % (size, ' + vision LoRA' if adapters else '', ' | '.join(parts), result['train50']['g49_cm'], result['train50']['n']))


if __name__ == '__main__':
    main(*sys.argv[1:4])
