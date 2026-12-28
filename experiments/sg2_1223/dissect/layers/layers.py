"""Linear probe on every stage of SmolVLA's vision encoder, frozen and with the vision LoRA (CPU only).

Head camera 49 frames before the grasp; targets are the bottle pixel in the first head frame and the left hand position at the
grasp. Fit on the 78 training episodes, tested on the 14 held-out ones (as dissect/causal M2). Stages: patch embedding, the 12
blocks, the final layer norm, the connector. Poolings: pool8 = token grid averaged to 8x8 (the connector's own grid), full =
every token (32x32; connector 8x8), mean = one average token (position lost). `base` is the LoRA policy with its adapters set
to zero, which is the frozen tower.

usage: layers.py      writes layers.json next to this file
"""
import json
import os
import sys
import time
from pathlib import Path

os.environ['CUDA_VISIBLE_DEVICES'] = ''  # the GPU belongs to the running training chain
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
SG = HERE.parents[1]
for folder in (SG / 'dissect', SG / 'dissect/causal', SG / 'plan'):
    sys.path.insert(0, str(folder))

import common as K  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402
import torch.nn.functional as F  # noqa: E402
from safetensors import safe_open  # noqa: E402

import lora  # noqa: E402

torch.set_num_threads(8)
lora.install()

from lerobot.configs.policies import PreTrainedConfig  # noqa: E402
from lerobot.policies.factory import make_pre_post_processors  # noqa: E402
from lerobot.policies.smolvla.modeling_smolvla import SmolVLAPolicy  # noqa: E402

STAGES = ['patch_emb'] + ['block%d' % i for i in range(1, 13)] + ['final_norm', 'connector']
POOLS = ('pool8', 'full', 'mean')
LAMBDAS = (1e-4, 1e-3, 1e-2, 1e-1, 1.0, 10.0)
RNG_DRAWS = 10000

E = np.load(SG / 'dissect/causal/eps.npz')
META = json.loads((SG / 'dissect/causal/eps.json').read_text())
TRAIN = [n for n, m in META.items() if m['split'] == 'train' and m['grasp'] is not None and m['grasp'] >= 49]
HELD = [n for n, m in META.items() if m['split'] == 'held']
NAMES = TRAIN + HELD


def checkpoint_dir(seed):
    return SG / ('plan/runs/smolvla_lora_real_s%d/checkpoints/008000/pretrained_model' % seed)


def stored_adapters(seed):
    with safe_open(str(checkpoint_dir(seed) / 'model.safetensors'), framework='pt') as file:
        return {k[len('vision_lora.'):]: file.get_tensor(k) for k in file.keys() if k.startswith('vision_lora.')}


def set_adapters(policy, weights):
    """Load adapter weights (None = all zero output, the frozen tower) and check they arrived."""
    if weights is None:
        weights = {k: v * 0 if k.endswith('up.weight') else v for k, v in policy.vision_lora.state_dict().items()}
    policy.vision_lora.load_state_dict(weights)
    assert all(torch.equal(v.cpu(), weights[k].cpu().to(v.dtype)) for k, v in policy.vision_lora.state_dict().items())


def head_images():
    """uint8 HWC head frame 49 frames before the grasp of every episode."""
    frames = K.Frames('train')
    out = {}
    for name in TRAIN:
        sample = frames(META[name]['ep'], META[name]['grasp'] - 49)
        out[name] = (sample['observation.images.head'] * 255).round().byte().permute(1, 2, 0).numpy()
    for name in HELD:
        out[name] = E[name + '/49/head']
    return out


def targets():
    def bottle(name):
        img = E[name + '/0/head']
        r, g, b = (img[..., i].astype(int) for i in range(3))
        ys, xs = np.nonzero((g > r + 25) & (g > b + 5) & (g > 60))
        keep = (abs(xs - np.median(xs)) < 60) & (abs(ys - np.median(ys)) < 60)
        return [xs[keep].mean(), ys[keep].mean()]

    def hand(name):
        action = E[name + '/action']
        return K.tip_cm('l', action[min(META[name]['grasp'], len(action) - 1), :7])

    return {key: np.array([f(n) for n in NAMES], np.float64) for key, f in (('hand_cm', hand), ('bottle_px', bottle))}


@torch.no_grad()
def extract(policy, pre, images):
    """{stage: (episodes, side, side, width) float16}."""
    vision = policy.model.vlm_with_expert.get_vlm_model().vision_model
    seen = {}

    def keep(stage):
        def hook(_module, _inputs, output):
            out = output[0] if isinstance(output, tuple) else output
            seen[stage] = getattr(out, 'last_hidden_state', out)
        return hook

    modules = [vision.embeddings] + list(vision.encoder.layers) + [vision.post_layernorm,
                                                                   policy.model.vlm_with_expert.get_vlm_model().connector]
    hooks = [m.register_forward_hook(keep(s)) for s, m in zip(STAGES, modules)]
    out, started = {}, time.time()
    for i, name in enumerate(NAMES):
        batch = {'observation.images.' + c: torch.zeros(1, 3, *images[name].shape[:2]) for c in K.CAMS}
        batch['observation.images.head'] = torch.from_numpy(images[name].copy()).permute(2, 0, 1)[None].float() / 255
        batch['observation.state'] = torch.zeros(1, 16)
        batch['task'] = ['bin the green bottle']
        prepared, _ = policy.prepare_images(pre(batch))
        policy.model.vlm_with_expert.embed_image(prepared[0])
        for stage in STAGES:
            tokens = seen[stage][0].float()
            side = int(round(tokens.shape[0] ** 0.5))
            if stage not in out:
                out[stage] = np.zeros((len(NAMES), side, side, tokens.shape[1]), np.float16)
            out[stage][i] = tokens.reshape(side, side, -1).numpy()
        if i % 30 == 0:
            print('  image %d %.0f s' % (i, time.time() - started), flush=True)
    for hook in hooks:
        hook.remove()
    return out


def pooled(grid, how):
    """(episodes, D) float32."""
    if how == 'full':
        return grid.reshape(len(grid), -1).astype(np.float32)
    if how == 'mean':
        return grid.astype(np.float32).mean((1, 2))
    x = torch.from_numpy(grid.astype(np.float32)).permute(0, 3, 1, 2)
    return F.adaptive_avg_pool2d(x, 8).flatten(1).numpy()


def ridge(x, y):
    """Dual ridge fit on the training rows, strength by leave-one-out; returns (held predictions, training LOO predictions)."""
    n = len(TRAIN)
    x_mean, y_mean = x[:n].mean(0), y[:n].mean(0)
    x = (x - x_mean).astype(np.float64)
    gram, cross, yc = x[:n] @ x[:n].T, x[n:] @ x[:n].T, y[:n] - y_mean
    scale = np.trace(gram) / n
    best = None
    for lam in LAMBDAS:
        inverse = np.linalg.inv(gram + lam * scale * np.eye(n))
        hat = gram @ inverse
        residual = (yc - hat @ yc) / np.clip(1 - np.diag(hat) - 1 / n, 1e-6, None)[:, None]
        score = float((residual ** 2).mean())
        if best is None or score < best[0]:
            best = (score, y_mean + cross @ inverse @ yc, y[:n] - residual, lam)
    return best[1], best[2], best[3]


def probe(features, y):
    out = {}
    for stage in STAGES:
        for how in POOLS:
            x = pooled(features[stage], how)
            for key, value in y.items():
                held, loo, lam = ridge(x, value)
                out['%s|%s|%s' % (stage, how, key)] = dict(
                    held=np.linalg.norm(held - value[len(TRAIN):], axis=1).tolist(),
                    loo=np.linalg.norm(loo - value[:len(TRAIN)], axis=1).tolist(), lam=lam)
    return out


def interval(values):
    values = np.asarray(values)
    index = np.random.default_rng(0).integers(len(values), size=(RNG_DRAWS, len(values)))
    return [float(values.mean())] + np.percentile(values[index].mean(1), [2.5, 97.5]).tolist()


def text(v):
    return '%.2f [%.2f, %.2f]' % tuple(v)


def report(result, y):
    for key, value in y.items():
        train_mean = value[:len(TRAIN)].mean(0)
        print('\n==== %s | answering the training average: held %s' % (
            key, text(interval(np.linalg.norm(value[len(TRAIN):] - train_mean, axis=1)))))
        for split in ('held', 'loo'):
            for variant, rows in result.items():
                for how in POOLS:
                    print('-- %s %s %s n=%d: stage err | minus connector | minus previous stage' % (
                        variant, how, split, len(rows['patch_emb|%s|%s' % (how, key)][split])))
                    previous = None
                    last = np.array(rows['connector|%s|%s' % (how, key)][split])
                    for stage in STAGES:
                        e = np.array(rows['%s|%s|%s' % (stage, how, key)][split])
                        step = '' if previous is None else text(interval(e - previous))
                        print('   %-11s %s | %s | %s' % (stage, text(interval(e)), text(interval(e - last)), step))
                        previous = e
        print('\n-- LoRA minus frozen, paired per episode (negative = LoRA better)')
        for variant in result:
            if variant == 'base':
                continue
            for how in POOLS:
                for split in ('held', 'loo'):
                    print('   %s %s %s' % (variant, how, split))
                    for stage in STAGES:
                        name = '%s|%s|%s' % (stage, how, key)
                        d = np.array(result[variant][name][split]) - np.array(result['base'][name][split])
                        print('     %-11s %s' % (stage, text(interval(d))))


def main():
    path = str(checkpoint_dir(1))
    config = PreTrainedConfig.from_pretrained(path)
    config.device = 'cpu'
    policy = SmolVLAPolicy.from_pretrained(path, config=config).eval()
    pre, _ = make_pre_post_processors(policy.config, pretrained_path=path,
                                      preprocessor_overrides={'device_processor': {'device': 'cpu'}})
    adapters = dict(base=None, lora_s1=stored_adapters(1), lora_s2=stored_adapters(2))
    images, y = head_images(), targets()
    print('train %d held %d' % (len(TRAIN), len(HELD)), flush=True)
    result, change, base = {}, {}, None
    for variant, weights in adapters.items():
        set_adapters(policy, weights)
        print(variant, flush=True)
        features = extract(policy, pre, images)
        if base is None:
            base = features
            # the zeroed tower has to reproduce the frozen features stored by the earlier probe
            old = np.load(SG / 'dissect/causal/feats.npz')
            stored = np.stack([old['all|%s/g49|connector' % n][0] for n in NAMES]).astype(np.float32)
            now = features['connector'].reshape(stored.shape).astype(np.float32)
            print('connector vs dissect/causal/feats.npz: relative difference %.4f' % (
                np.linalg.norm(now - stored) / np.linalg.norm(stored)), flush=True)
        else:
            change[variant] = {s: float(np.mean([np.linalg.norm(features[s][i].astype(np.float32) - base[s][i]) /
                                                 np.linalg.norm(base[s][i].astype(np.float32))
                                                 for i in range(len(NAMES))])) for s in STAGES}
            print('relative feature change', {s: round(v, 4) for s, v in change[variant].items()}, flush=True)
        result[variant] = probe(features, y)
        (HERE / 'layers.json').write_text(json.dumps(dict(train=TRAIN, held=HELD, change=change, probe=result)))
    report(result, y)


if __name__ == '__main__':
    main()
