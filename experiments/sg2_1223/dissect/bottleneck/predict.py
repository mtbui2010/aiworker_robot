"""CPU predictions of R, E0, E6 (seeds 1 and 2) for the T3 and T2 images, in batches of asks.

usage: predict.py. One process, one checkpoint loaded at a time, the image embeddings cached across the six (the vision
part is frozen). Stops by itself when less than 15 GB of RAM is available, and resumes where it stopped.
writes preds_all.npz: model_s<seed>|draw|ask -> (50, 7) left-arm chunk
"""
import json
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
OUT = Path(__file__).resolve().parent
# the causal study's "predict" module must win over this file of the same name
sys.path = [str(OUT.parent / 'causal')] + [p for p in sys.path if p != str(OUT)]

import numpy as np  # noqa: E402
import predict as P  # noqa: E402  (hides the GPU before torch is used)
import torch  # noqa: E402

torch.set_num_threads(10)
BATCH = 4
MIN_FREE_GB = 15
RUNS = dict(real='runs/smolvla_1223_s%d', e0='plan/runs/smolvla_e0_base_s%d', e6='plan/runs/smolvla_e6_more_realbase_s%d')
CAMS = P.CAMS


def t3_asks():
    t3 = np.load(OUT / 't3.npz')
    names = json.loads((OUT / 't3.json').read_text())
    edits = ('none', 'bottle', 'bottle_ctrl', 'arm', 'arm_ctrl', 'grey_wrist_l', 'grey_wrist_r', 'grey_head', 'ring',
             'ring_ctrl', 'background')
    for edit in edits:  # edit by edit, so a stopped run still has whole conditions
        for name in names:
            m = P.META[name]
            images = {c: t3['%s/none/%s' % (name, c)] for c in CAMS}
            if edit.startswith('grey_'):
                images[edit[5:]] = t3['%s/%s/%s' % (name, edit, edit[5:])]
            else:
                images['head'] = t3['%s/%s/head' % (name, edit)]
            yield 't3/%s/%s' % (name, edit), images, P.E[name + '/state'][m['grasp'] - 49]


def t2_asks(leads):
    t2 = np.load(OUT / 't2.npz')
    for key in [k[:-6] for k in t2.files if k.endswith('/state')]:
        if key.split('/')[1] in leads:
            yield 't2/' + key, {c: t2[key + '/' + c] for c in CAMS}, t2[key + '/state']


@torch.no_grad()
def run(policy, pre, post, part, noise):
    """(len(part), 50, 7) chunks, every ask with the same noise."""
    batch = {'observation.images.' + c: torch.stack([torch.from_numpy(i[c].copy()).permute(2, 0, 1) for _, i, _ in part]).float() / 255
             for c in CAMS}
    batch['observation.state'] = torch.from_numpy(np.stack([np.asarray(s, np.float32) for _, _, s in part]))
    batch['task'] = [P.PROMPT] * len(part)
    chunk = post(policy.predict_action_chunk(pre(batch), noise=noise.repeat(len(part), 1, 1)))
    return chunk[:, :50, :7].float().numpy()


def free_gb():
    line = next(l for l in Path('/proc/meminfo').read_text().splitlines() if l.startswith('MemAvailable'))
    return int(line.split()[1]) / 1024 ** 2


def stop_if_low(path, out):
    if free_gb() < MIN_FREE_GB:
        np.savez(path, **out)
        raise SystemExit('stopped: only %.1f GB of RAM available' % free_gb())


def main():
    path = OUT / 'preds_all.npz'
    out = dict(np.load(path)) if path.exists() else {}
    # image embeddings survive a restart (keys are content hashes: the runner fixes PYTHONHASHSEED)
    store = OUT / 'embed_cache.pt'
    if store.exists():
        P.CACHE.update(torch.load(store, weights_only=False))
    t3 = list(t3_asks())
    group = lambda *edits: [a for a in t3 if a[0].split('/')[2] in edits]  # noqa: E731
    # most telling first; the unedited held-out asks are not repeated: the causal study has them with the same noise
    stages = [group('bottle', 'bottle_ctrl') + list(t2_asks(('49',))),
              group('arm', 'arm_ctrl', 'grey_wrist_l', 'grey_wrist_r') + list(t2_asks(('start',))),
              list(t2_asks(('100', '30'))),
              group('grey_head', 'background', 'ring', 'ring_ctrl')]
    started = time.time()
    loaded = None
    # real-only, both seeds, through every stage; then the co-trained ones
    for models in (('real',), ('e0', 'e6')):
        for number, asks in enumerate(stages):
            for seed in (1, 2):
                for model in models:
                    name = '%s_s%d' % (model, seed)
                    todo = [a for a in asks if '%s|0|%s' % (name, a[0]) not in out]
                    if not todo:
                        continue
                    stop_if_low(path, out)
                    if loaded != name:
                        P.MODELS = {model: RUNS[model] % seed}
                        policy = pre = post = None  # free the last checkpoint before the next one is read
                        policy, pre, post = P.load(model)
                        loaded = name
                    torch.manual_seed(1234)
                    noise = policy.model.sample_noise((1, policy.config.chunk_size, policy.config.max_action_dim), 'cpu')
                    for start in range(0, len(todo), BATCH):
                        stop_if_low(path, out)
                        part = todo[start:start + BATCH]
                        for ask, chunk in zip(part, run(policy, pre, post, part, noise)):
                            out['%s|0|%s' % (name, ask[0])] = chunk.astype(np.float32)
                        np.savez(path, **out)
                        torch.save(P.CACHE, store)
                        print('stage %d %s %d/%d %.0f s, free %.0f GB' % (
                            number, name, start + len(part), len(todo), time.time() - started, free_gb()), flush=True)
            print('stage %d done for %s' % (number, models), flush=True)


if __name__ == '__main__':
    main()
