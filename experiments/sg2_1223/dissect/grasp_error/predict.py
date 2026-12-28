"""Predictions of the four SmolVLA checkpoints before the grasp, on the real train and held-out episodes, plus head-image edits.

Read-only on models and data; writes preds.npz, meta.json and edit_check.jpg next to this file.
Noise draw d is the one eval_1223.py gets with seed 1234 + d.
"""
import json
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import common as K
import numpy as np
import torch
from PIL import Image, ImageDraw, ImageFilter

import probe_ckpt as P
from bottle_map import green_blob
from lerobot.policies.factory import make_pre_post_processors

LEADS = (49, 30, 15, 0)
DRAWS = 8
BATCH = 16
GPU_CAP_GB = 3.6
MODELS = dict(real_s1='runs/smolvla_1223_s1', real_s2='runs/smolvla_1223_s2',
              co80_s1='plan/runs/smolvla_e1_real80_s1', co80_s2='plan/runs/smolvla_e1_real80_s2')
SHIFTS = dict(same=(0, 0), left=(-60, 0), right=(60, 0), up=(0, -40), down=(0, 40))
HEAD = 'observation.images.head'


def to_uint8(sample):
    """Observations only, images as uint8 to keep the cache small."""
    return {k: (v * 255).round().to(torch.uint8) if 'images' in k else v.clone()
            for k, v in sample.items() if k.startswith('observation.')}


def bottle_mask(img):
    """Pixels of the bottle: the green cluster, extended upwards for the cap, dilated."""
    r, g, b = (img[..., i].astype(int) for i in range(3))
    green = (g > r + 25) & (g > b + 5) & (g > 60)
    ys, xs = np.nonzero(green)
    near = (abs(xs - np.median(xs)) < 60) & (abs(ys - np.median(ys)) < 60)
    mask = np.zeros_like(green)
    mask[ys[near], xs[near]] = True
    for k in (5, 10, 15, 20, 25):
        mask[:-k] |= mask[k:]
    return np.asarray(Image.fromarray(mask.astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(15))) > 0


def move_bottle(img, plate, shift):
    """Fill the bottle with the pixels of a plate frame (bottle elsewhere), then paste the bottle shifted; shift None removes it."""
    mask = bottle_mask(img)
    out = img.copy()
    out[mask] = plate[mask]
    if shift is not None:
        ys, xs = np.nonzero(mask)
        ny, nx = ys + shift[1], xs + shift[0]
        ok = (ny >= 0) & (ny < img.shape[0]) & (nx >= 0) & (nx < img.shape[1])
        out[ny[ok], nx[ok]] = img[ys[ok], xs[ok]]
    return out


def collect():
    """Samples to ask, their description, and the per-episode facts."""
    samples, asks, facts = [], [], {}
    for split in ('train', 'held'):
        info, frames = K.episodes(split), K.Frames(split)
        for e in sorted(info):
            grasp = info[e]['grasp']
            if grasp is None or grasp < max(LEADS):
                continue
            first = to_uint8(frames(e, 0))
            blob = green_blob(first[HEAD].permute(1, 2, 0).numpy())
            state, action = info[e]['state'], info[e]['action']
            facts['%s%d' % (split, e)] = dict(
                split=split, ep=e, day='new' if e >= dict(train=51, held=8)[split] else 'old', blob=blob[:2] if blob else None,
                grasp=grasp, action={str(l): action[grasp - l, :7].tolist() for l in LEADS},
                state={str(l): state[grasp - l, :7].tolist() for l in LEADS},
                action_grasp=action[grasp, :7].tolist(), state_grasp=state[grasp, :7].tolist(),
                first_head=first[HEAD])
            for lead in LEADS:
                samples.append(to_uint8(frames(e, grasp - lead)))
                asks.append(dict(key='%s%d' % (split, e), lead=lead, edit=None))
        print(split, 'frames decoded', flush=True)
    return samples, asks, facts


def add_edits(samples, asks, facts):
    """Head-image edits of the held-out frames asked 49 frames before the grasp."""
    tiles = []
    base = {a['key']: s for a, s in zip(asks, samples) if a['lead'] == 49}
    for key, fact in facts.items():
        if fact['split'] != 'held' or fact['blob'] is None:
            continue
        # plate: the same-day episode whose bottle is farthest away
        donors = [f for k, f in facts.items() if k != key and f['day'] == fact['day'] and f['blob'] is not None]
        donor = max(donors, key=lambda f: np.hypot(*np.subtract(f['blob'], fact['blob'])))
        plate = donor['first_head'].permute(1, 2, 0).numpy()
        img = base[key][HEAD].permute(1, 2, 0).numpy()
        for name, shift in list(SHIFTS.items()) + [('removed', None)]:
            edited = move_bottle(img, plate, shift)
            sample = dict(base[key], **{HEAD: torch.from_numpy(edited).permute(2, 0, 1)})
            samples.append(sample)
            asks.append(dict(key=key, lead=49, edit=name))
            if len(tiles) < 5 * 7:
                tiles.append((key + ' ' + name, edited))
        if len(tiles) <= 5 * 7 and len(tiles) % 7 == 6:
            tiles.append((key + ' original', img))
    sheet = Image.new('RGB', (424 * 7, 240 * ((len(tiles) + 6) // 7)))
    for i, (label, img) in enumerate(tiles):
        tile = Image.fromarray(img).resize((424, 240))
        ImageDraw.Draw(tile).text((5, 5), label, fill=(255, 0, 0))
        sheet.paste(tile, (424 * (i % 7), 240 * (i // 7)))
    sheet.save(HERE / 'edit_check.jpg')


def device_for_next_model():
    used = int(subprocess.check_output(['nvidia-smi', '--query-gpu=memory.used', '--format=csv,noheader,nounits']).split()[0])
    print('GPU used before load: %d MiB' % used, flush=True)
    return 'cuda' if used < 15000 else 'cpu'


def predict(run, samples):
    """(samples, draws, 50, 7) left-arm chunks in radians."""
    path = str(K.FT / 'sg2_1223' / run / 'checkpoints/008000/pretrained_model')
    device = device_for_next_model()
    assert device == 'cuda', 'GPU too full, rerun later'
    policy = P.load_policy(path)
    pre, post = make_pre_post_processors(policy.config, pretrained_path=path)
    noise = []
    for d in range(DRAWS):
        torch.manual_seed(P.SEED + d)
        noise.append(policy.model.sample_noise((1, policy.config.chunk_size, policy.config.max_action_dim), device))
    noise = torch.cat(noise)
    out = []
    per_batch = BATCH // DRAWS
    for start in range(0, len(samples), per_batch):
        part = [s for s in samples[start:start + per_batch] for _ in range(DRAWS)]
        batch = {k: torch.stack([s[k] for s in part]) for k in part[0]}
        batch = {k: v.float() / 255 if 'images' in k else v for k, v in batch.items()}
        batch['task'] = [P.PROMPT] * len(part)
        with torch.no_grad():
            chunk = post(policy.predict_action_chunk(pre(batch), noise=noise.repeat(len(part) // DRAWS, 1, 1)))
        out.append(chunk[:, :50, :7].float().cpu().numpy().reshape(-1, DRAWS, 50, 7))
    print(run, 'peak torch memory %.2f GB' % (torch.cuda.max_memory_reserved() / 1e9), flush=True)
    del policy
    torch.cuda.empty_cache()
    return np.concatenate(out)


def main():
    total = torch.cuda.get_device_properties(0).total_memory
    torch.cuda.set_per_process_memory_fraction(GPU_CAP_GB * 1e9 / total)
    samples, asks, facts = collect()
    add_edits(samples, asks, facts)
    for fact in facts.values():
        del fact['first_head']
    (HERE / 'meta.json').write_text(json.dumps(dict(asks=asks, facts=facts)))
    print(len(samples), 'samples', flush=True)
    preds = {}
    for name, run in MODELS.items():
        started = time.time()
        preds[name] = predict(run, samples)
        np.savez_compressed(HERE / 'preds.npz', **preds)
        print(name, 'done in %.0f s' % (time.time() - started), flush=True)


if __name__ == '__main__':
    main()
