"""Carry and release moments, which eval_1223 does not ask: hand error in cm (mean of 8 draws), per episode.

c49l / c49r  asked 5 frames after the left grasp, left / right hand at chunk step 49
b49 / b20    asked 49 / 20 frames before the release over the bin, right hand at that step

usage: extra_asks.py OUT_DIR ROW__SEED=CHECKPOINT ...   writes OUT_DIR/ROW__SEED.json (kept if it exists). Checkpoints with a
float32 expert (all here) are loaded as float32; phase-mix ones go through eval_phase.py, which calls score() itself.
"""
import json
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import numpy as np  # noqa: E402

import eval_1223  # noqa: E402
import fp32rel  # noqa: E402

E = eval_1223
ASKS = ('c49l', 'c49r', 'b49', 'b20')


def release_frame(info):
    """First frame after the right grasp at which the right gripper opens again."""
    state, start = info['state'], info['right_close']
    if start is None:
        return None
    mid = (state[:, 15].min() + state[:, 15].max()) / 2
    hit = np.nonzero((state[start:-1, 15] > mid) & (state[start + 1:, 15] <= mid))[0]
    return int(hit[0]) + 1 + start if len(hit) else None


def moment(info, name):
    """(asked frame, chunk step) of one ask, or None."""
    if name.startswith('c'):
        return None if info['grasp'] is None else (info['grasp'] + 5, 49)
    release, lead = release_frame(info), int(name[1:])
    return None if release is None or release - lead < 0 else (release - lead, lead)


def score(path, has_strip):
    """{group: {ask: {episode: cm}}} of one checkpoint."""
    policy = E.P.load_policy(path)
    pre, post = E.make_pre_post_processors(policy.config, pretrained_path=path)
    out = {}
    sets = [('old', E.HELD, range(8)), ('new', E.HELD, range(8, 14))]
    if has_strip:
        strip = json.loads((HERE / 'strip_episodes.json').read_text())['strip_train_episodes']
        sets.append(('strip', E.TRAIN, strip))
    for group, root, episodes in sets:
        info = E.load_info(root)
        data = E.LeRobotDataset('local/extra', root=root, video_backend='pyav',
                                delta_timestamps={'action': [i / E.P.FPS for i in range(E.P.CHUNK)]})
        first = {}
        for i, episode in enumerate(data.hf_dataset['episode_index']):
            first.setdefault(int(episode), i)
        out[group] = {name: {} for name in ASKS}
        for episode in episodes:
            chunks = {}
            for name in ASKS:
                found = moment(info[episode], name)
                if found is None:
                    continue
                frame, step = found
                if frame not in chunks:
                    sample = data[first[episode] + frame]
                    chunks[frame] = np.array([E.P.chunk(policy, pre, post, sample, seed=E.P.SEED + d) for d in range(8)])
                side, arm = ('l', slice(0, 7)) if name == 'c49l' else ('r', slice(8, 15))
                action = info[episode]['action']
                target = action[min(frame + step, len(action) - 1), arm]
                tip = E.tip_cm(side, chunks[frame][:, step, arm]).mean(0)
                out[group][name][episode] = float(np.linalg.norm(tip - E.tip_cm(side, target)))
        print(group, ' '.join('%s %.1f (n=%d)' % (n, np.mean(list(v.values())), len(v)) for n, v in out[group].items() if v),
              flush=True)
    return out


def ram_free_mib():
    return int(next(line for line in open('/proc/meminfo') if line.startswith('MemAvailable')).split()[1]) // 1024


def main(out_dir, jobs):
    fp32rel.install_fp32()
    out_dir = Path(out_dir)
    out_dir.mkdir(exist_ok=True)
    for job in jobs:
        name, path = job.split('=', 1)
        target = out_dir / (name + '.json')
        if target.exists():
            continue
        while ram_free_mib() < 12000:              # leave the running training its memory
            time.sleep(60)
        print(name, flush=True)
        target.write_text(json.dumps(score(path, 'strip' in name.split('__')[0])))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2:])
