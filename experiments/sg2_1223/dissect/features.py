"""Probes 2 and 4a: what the image encoders' features hold (ridge probe) and how far sim frames are from real ones.

Frames per episode: 'first' (arm at rest) and 'g49' (49 frames before the grasp). Encoders: the SmolVLA vision tower plus
connector (frozen in training, so one set for every SmolVLA run), ACT's trained ResNet18 and the ImageNet ResNet18 it started
from. writes dissect/features.json and dissect/bottle_check.jpg
"""
import json
import sys

import common as K
import numpy as np
import torch
import torchvision
from PIL import Image, ImageDraw

import probe_ckpt as P
from bottle_map import green_blob
from lerobot.policies.factory import make_pre_post_processors

PHASES = ('first', 'g49')
SIM_EPISODES = 100
LAMBDAS = (1e-4, 1e-3, 1e-2, 1e-1, 1.0, 10.0)
BATCH = 8
RUNS = K.FT / 'sg2_1223/runs'


def load(path):
    policy = P.load_policy(str(path))
    pre, _ = make_pre_post_processors(policy.config, pretrained_path=str(path))
    return policy, pre


def extractors():
    """{name: (preprocessor, function(preprocessed batch, camera index) -> (B, D))}."""
    smol, smol_pre = load(RUNS / 'smolvla_1223_s1/checkpoints/008000/pretrained_model')
    act, act_pre = load(RUNS / 'act_1223_s1/checkpoints/020000/pretrained_model')
    base = torchvision.models.resnet18()
    base.load_state_dict(torch.load(K.Path.home() / '.cache/torch/hub/checkpoints/resnet18-f37072fd.pth', weights_only=True))
    base = torch.nn.Sequential(*list(base.children())[:-2]).to('cuda').eval()

    def smol_features(batch, cam):
        images, _ = smol.prepare_images(batch)
        return smol.model.vlm_with_expert.embed_image(images[cam]).flatten(1)

    def resnet(net, key):
        def run(batch, cam):
            out = net(batch['observation.images.' + K.CAMS[cam]])
            out = out['feature_map'] if isinstance(out, dict) else out
            return torch.nn.functional.adaptive_avg_pool2d(out, (4, 7)).flatten(1)
        return run

    return dict(smolvla_frozen=(smol_pre, smol_features), act_trained=(act_pre, resnet(act.model.backbone, 'act')),
                resnet_imagenet=(act_pre, resnet(base, 'base')))


def shrink(sample):
    """Keep the observations only, images as uint8 to save memory."""
    return {k: (v * 255).round().to(torch.uint8) if 'images' in k else v for k, v in sample.items() if k.startswith('observation.')}


def samples():
    """Per dataset: the frames of every phase and the episode table."""
    out = {}
    for name in K.ROOTS:
        info = K.episodes(name)
        eps = [e for e in sorted(info) if info[e]['grasp'] is not None and info[e]['grasp'] >= 49]
        if name in ('sim', 'room'):
            eps = eps[:SIM_EPISODES]
        frames = K.Frames(name)
        picked = {'first': [], 'g49': []}
        for e in eps:
            picked['first'].append(shrink(frames(e, 0)))
            picked['g49'].append(shrink(frames(e, info[e]['grasp'] - 49)))
        state = {p: np.array([s['observation.state'].numpy() for s in picked[p]]) for p in PHASES}
        joints = np.array([info[e]['state'][info[e]['grasp'], 0:7] for e in eps])
        out[name] = dict(eps=eps, picked=picked, state=state, tip=K.tip_cm('l', joints), joints=joints)
        print(name, len(eps), 'episodes loaded', flush=True)
    return out


def features(pre, function, items):
    """{camera: (n, D) float32} for a list of samples."""
    out = {c: [] for c in K.CAMS}
    for start in range(0, len(items), BATCH):
        part = items[start:start + BATCH]
        batch = {k: torch.stack([s[k] for s in part]) for k in part[0]}
        batch = {k: v.float() / 255 if 'images' in k else v for k, v in batch.items()}
        batch['task'] = [P.PROMPT] * len(part)
        with torch.no_grad():
            batch = pre(batch)
            for i, cam in enumerate(K.CAMS):
                out[cam].append(function(batch, i).float().cpu().numpy())
    return {c: np.concatenate(v) for c, v in out.items()}


def ridge(x, y, query):
    """Linear ridge in dual form; the strength is chosen by leave-one-out on the fit set."""
    x_mean, y_mean, n = x.mean(0), y.mean(0), len(x)
    xc, yc = (x - x_mean).astype(np.float64), y - y_mean
    gram = xc @ xc.T
    scale = np.trace(gram) / n
    best = None
    for lam in LAMBDAS:
        inverse = np.linalg.inv(gram + lam * scale * np.eye(n))
        hat = gram @ inverse
        loo = (yc - hat @ yc) / np.clip(1 - np.diag(hat) - 1 / n, 1e-6, None)[:, None]
        score = float((loo ** 2).mean())
        if best is None or score < best[0]:
            best = (score, inverse @ yc)
    return y_mean + (query - x_mean) @ xc.T @ best[1]


def score(pred, true, mean):
    error = np.linalg.norm(pred - true, axis=1)
    return dict(err=float(error.mean()), average=float(np.linalg.norm(mean - true, axis=1).mean()),
                skill=float(1 - ((pred - true) ** 2).sum() / ((mean - true) ** 2).sum()), each=error.tolist())


def bottle_positions(data):
    """Bottle pixel position in the first head frame of the real episodes; a montage of the held-out ones for checking."""
    out = {}
    for name in ('train', 'held'):
        rows, tiles = [], []
        for s in data[name]['picked']['first']:
            img = s['observation.images.head'].permute(1, 2, 0).numpy()
            blob = green_blob(img)
            rows.append(blob[:2] if blob else (np.nan, np.nan))
            if name == 'held':
                tile = Image.fromarray(img)
                if blob:
                    ImageDraw.Draw(tile).ellipse([blob[0] - 25, blob[1] - 25, blob[0] + 25, blob[1] + 25], outline=(255, 0, 0), width=4)
                tiles.append(tile.resize((283, 160)))
        out[name] = np.array(rows)
        if tiles:
            sheet = Image.new('RGB', (283 * 5, 160 * 3))
            for i, tile in enumerate(tiles):
                sheet.paste(tile, (283 * (i % 5), 160 * (i // 5)))
            sheet.save(K.OUT / 'bottle_check.jpg')
    return out


def sim_vs_real(feats, data):
    """Separability and nearest-neighbour distance between real and each sim set, per camera."""
    out = {}
    for cam in K.CAMS:
        stack = {n: np.concatenate([feats[n][p][cam] for p in PHASES]) for n in K.ROOTS}
        for sim in ('sim', 'room'):
            n_sim = len(data[sim]['eps'])
            fit_index = np.r_[0:70, n_sim:n_sim + 70]
            test_index = np.r_[70:n_sim, n_sim + 70:2 * n_sim]
            x = np.concatenate([stack['train'], stack[sim][fit_index]])
            y = np.r_[np.ones(len(stack['train'])), -np.ones(len(fit_index))][:, None]
            query = np.concatenate([stack['held'], stack[sim][test_index]])
            pred = ridge(x, y, query)[:, 0]
            real_ok = float((pred[:len(stack['held'])] > 0).mean())
            sim_ok = float((pred[len(stack['held']):] < 0).mean())
            near = {}
            for phase in PHASES:
                held = feats['held'][phase][cam]
                to_real = [np.linalg.norm(feats['train'][phase][cam] - h, axis=1).min() for h in held]
                to_sim = [np.linalg.norm(feats[sim][phase][cam][:78] - h, axis=1).min() for h in held]
                near[phase] = float(np.median(np.array(to_sim) / np.array(to_real)))
            out['%s_%s' % (sim, cam)] = dict(accuracy=(real_ok + sim_ok) / 2, nn_ratio=near)
    return out


def main():
    data = samples()
    bottle = bottle_positions(data)
    mean_tip = data['train']['tip'].mean(0)
    result = dict(n={k: len(v['eps']) for k, v in data.items()}, probe={}, sim_real={})
    result['bottle_found'] = {k: int(np.isfinite(v[:, 0]).sum()) for k, v in bottle.items()}
    ok = {k: np.isfinite(v[:, 0]) for k, v in bottle.items()}

    def probe(name, x_of):
        """Score one input set: x_of(dataset, phase) -> (n, D)."""
        for phase in PHASES:
            tip = ridge(x_of('train', phase), data['train']['tip'], x_of('held', phase))
            row = dict(grasp_cm=score(tip, data['held']['tip'], mean_tip))
            px = ridge(x_of('train', phase)[ok['train']], bottle['train'][ok['train']], x_of('held', phase)[ok['held']])
            row['bottle_px'] = score(px, bottle['held'][ok['held']], bottle['train'][ok['train']].mean(0))
            for sim in ('sim', 'room'):
                xs = np.concatenate([x_of('train', phase), x_of(sim, phase)])
                ys = np.concatenate([data['train']['tip'], data[sim]['tip']])
                row['grasp_cm_with_' + sim] = score(ridge(xs, ys, x_of('held', phase)), data['held']['tip'], mean_tip)
            result['probe']['%s %s' % (name, phase)] = row
            print('%-28s %-5s grasp %.1f cm (avg %.1f) | bottle %.0f px (avg %.0f) | +sim %.1f +room %.1f' % (
                name, phase, row['grasp_cm']['err'], row['grasp_cm']['average'], row['bottle_px']['err'],
                row['bottle_px']['average'], row['grasp_cm_with_sim']['err'], row['grasp_cm_with_room']['err']), flush=True)

    probe('state_only', lambda n, p: data[n]['state'][p])
    for enc, (pre, function) in extractors().items():
        feats = {n: {p: features(pre, function, data[n]['picked'][p]) for p in PHASES} for n in K.ROOTS}
        for cam in K.CAMS:
            probe('%s %s' % (enc, cam), lambda n, p: feats[n][p][cam])
        probe('%s all_cams' % enc, lambda n, p: np.concatenate([feats[n][p][c] for c in K.CAMS], 1))
        result['sim_real'][enc] = sim_vs_real(feats, data)
        print(enc, json.dumps(result['sim_real'][enc]), flush=True)
    (K.OUT / 'features.json').write_text(json.dumps(result))


if __name__ == '__main__':
    sys.exit(main())
