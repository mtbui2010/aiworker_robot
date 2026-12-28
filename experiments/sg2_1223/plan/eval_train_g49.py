"""g49 error (cm) of a checkpoint on its own training episodes, measured as eval_1223.py measures it on the held-out ones.

usage: eval_train_g49.py CHECKPOINT_DIR N_DEMOS OUT_JSON     N_DEMOS = 20, 40, 60 or 78
Also reports the mean over the 20 episodes every size was trained on, which is comparable across sizes.
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np

import eval_1223 as E

DRAWS = 8
SUBSETS = Path(__file__).resolve().parent / 'lc_episodes.json'


def main(path, size, out_json):
    subsets = json.loads(SUBSETS.read_text())['subsets']
    info = E.load_info(E.TRAIN)
    episodes = sorted(info) if size == '78' else subsets[size]
    policy = E.P.load_policy(path)
    pre, post = E.make_pre_post_processors(policy.config, pretrained_path=path)
    data = E.LeRobotDataset('local/train', root=E.TRAIN, video_backend='pyav',
                            delta_timestamps={'action': [i / E.P.FPS for i in range(E.P.CHUNK)]})
    first = {}
    for i, episode in enumerate(data.hf_dataset['episode_index']):
        first.setdefault(int(episode), i)
    errors = {}
    for episode in episodes:
        frame = E.ask_frame(info, episode, 'g49')
        if frame is None:
            continue
        sample = data[first[episode] + frame]
        chunks = np.array([E.P.chunk(policy, pre, post, sample, seed=E.P.SEED + d) for d in range(DRAWS)])
        target = E.C.target_joints(info, episode, 'g49', frame)
        tip = E.tip_cm('l', chunks[:, E.C.STEP, 0:7]).mean(0)
        errors[episode] = float(np.linalg.norm(tip - E.tip_cm('l', target)))
    common = [errors[e] for e in subsets['20'] if e in errors]
    result = dict(checkpoint=str(path), demos=int(size), n=len(errors), g49_cm=float(np.mean(list(errors.values()))),
                  g49_cm_common20=float(np.mean(common)), per_episode=errors)
    Path(out_json).write_text(json.dumps(result, indent=1))
    print('train g49: demos %s | own episodes %.2f cm (n=%d) | common 20 %.2f cm'
          % (size, result['g49_cm'], result['n'], result['g49_cm_common20']))


if __name__ == '__main__':
    main(*sys.argv[1:4])
