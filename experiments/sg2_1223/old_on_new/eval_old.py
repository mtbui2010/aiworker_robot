"""Score one old-data checkpoint on all 33 demos of 2026-12-23 (27 of the 1223 train set + 6 held-out), on CPU.

usage: eval_old.py NAME CHECKPOINT_DIR PROMPT DRAWS ASK[,ASK...] THREADS
Same measures as ../eval_1223.py (its helper functions are imported, not copied by hand). ASK is g100 g80 g60 g49 h20 h10 or grasp.
Writes NAME.json next to this file after every ask, so a stopped run keeps the finished asks.
"""
import json
import os
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import numpy as np
import torch

import eval_1223 as E
from lerobot.configs.policies import PreTrainedConfig
from lerobot.policies.factory import get_policy_class, make_pre_post_processors

P, C = E.P, E.C


def load_cpu(path):
    """The checkpoint on CPU (its config says cuda)."""
    config = PreTrainedConfig.from_pretrained(path)
    config.device = 'cpu'
    return get_policy_class(config.type).from_pretrained(path, config=config).to('cpu').eval()


def cache_prefix(policy):
    """SmolVLA only: encode the images once per sample and reuse it for every noise draw (the draws differ only in noise)."""
    cache = []
    if policy.config.type == 'smolvla':
        embed = policy.model.embed_prefix

        def cached(*args, **kwargs):
            if not cache:
                cache.append(embed(*args, **kwargs))
            return cache[0]

        policy.model.embed_prefix = cached
    return cache


def episodes_of_1223():
    """[(key, set name, episode index)] of the 33 demos recorded on 2026-12-23."""
    mapping = json.loads((E.FT / 'data_1223/mapping.json').read_text())
    train = [('t%d' % x['new'], 'train', x['new']) for x in mapping['sg2_1223_train'] if x['raw'].startswith('2026-12-23')]
    return train + [('h%d' % e, 'held', e) for e in range(8, 14)]


def main(name, path, prompt, draws, asks, threads):
    torch.set_num_threads(threads)
    P.PROMPT = prompt
    infos = {'train': E.load_info(E.TRAIN), 'held': E.load_info(E.HELD)}
    roots = {'train': E.TRAIN, 'held': E.HELD}
    data, first = {}, {}
    for key, root in roots.items():
        data[key] = LeRobot('local/' + key, root=root, video_backend='pyav',
                            delta_timestamps={'action': [i / P.FPS for i in range(P.CHUNK)]})
        first[key] = {}
        for i, ep in enumerate(data[key].hf_dataset['episode_index']):
            first[key].setdefault(int(ep), i)
    episodes = episodes_of_1223()
    assert len(episodes) == 33, len(episodes)
    if os.environ.get('SET') == 'old8':  # control: the 8 held-out episodes of 12-18, the day the models learned
        episodes = [('o%d' % e, 'held', e) for e in range(8)]

    todo = [ask for ask in asks if not (HERE / 'claims' / (name + '.' + ask)).exists()]
    if not todo:
        return
    policy = load_cpu(path)
    pre, post = make_pre_post_processors(policy.config, pretrained_path=path,
                                         preprocessor_overrides={'device_processor': {'device': 'cpu'}})
    cache = cache_prefix(policy)
    result = dict(checkpoint=path, prompt=prompt, draws=draws, asks={})
    started = time.time()
    for ask in todo:
        try:  # several lanes share the job list: whoever creates the claim file does the ask
            (HERE / 'claims' / (name + '.' + ask)).touch(exist_ok=False)
        except FileExistsError:
            continue
        rows = {}
        for key, kind, ep in episodes:
            info = infos[kind]
            if ask == 'grasp':
                if info[ep]['grasp'] is None:
                    continue
                sample = data[kind][first[kind][ep] + max(0, info[ep]['grasp'] - E.GRASP_AHEAD)]
                cache.clear()
                pred = P.chunk(policy, pre, post, sample)[E.GRASP_AHEAD, 0:7]
                rows[key] = float(np.abs(pred - info[ep]['state'][info[ep]['grasp'], 0:7]).mean())
            else:
                frame = E.ask_frame(info, ep, ask)
                if frame is None:
                    continue
                side, arm = C.side_of(ask), slice(0, 7) if ask[0] == 'g' else slice(8, 15)
                step = C.STEP if ask[0] == 'g' else int(ask[1:])
                sample = data[kind][first[kind][ep] + frame]
                cache.clear()  # new sample: the camera/text/state embedding must be computed again
                chunks = np.array([P.chunk(policy, pre, post, sample, seed=P.SEED + d) for d in range(draws)])
                if cache and not rows:  # once per ask: the cached prefix gives the same chunk as a fresh one
                    cache.clear()
                    fresh = P.chunk(policy, pre, post, sample, seed=P.SEED + draws - 1)
                    assert np.abs(fresh - chunks[-1]).max() < 1e-4, np.abs(fresh - chunks[-1]).max()
                target = C.target_joints(info, ep, ask, frame)
                tip = E.tip_cm(side, chunks[:, step, arm]).mean(0)
                rows[key] = float(np.linalg.norm(tip - E.tip_cm(side, target)))
                # predicted and recorded gripper position, for the split of the error by axis (split.py)
                result.setdefault('tips', {}).setdefault(ask, {})[key] = dict(
                    pred=tip.tolist(), target=E.tip_cm(side, target).tolist(), joints=chunks[:, step, arm].tolist())
            if len(rows) == 1:
                print(name, ask, 'first episode done at %.0f s' % (time.time() - started), flush=True)
        result['asks'][ask] = rows
        own = dict(result, asks={ask: rows}, tips={ask: result.get('tips', {}).get(ask, {})})
        (HERE / (name + '__' + ask + '.json')).write_text(json.dumps(own, indent=1))
        new = [v for k, v in rows.items() if k[0] == 'h'] or [np.nan]
        print('%s %s: all33 %.3f (n=%d) held6 %.3f | %.0f s' % (name, ask, np.mean(list(rows.values())), len(rows),
                                                             np.mean(new), time.time() - started), flush=True)


if __name__ == '__main__':
    from lerobot.datasets.lerobot_dataset import LeRobotDataset as LeRobot
    name, path, prompt, draws, asks, threads = sys.argv[1:7]
    main(name, path, prompt, int(draws), asks.split(','), int(threads))
