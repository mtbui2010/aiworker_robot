"""Step 2 (lerobot05 python, CPU only): predictions of the three SmolVLA models for M1 and M3, features for M2.

usage: predict.py m13 | m2
The VLM is frozen and identical in the three models, so image embeddings are cached and shared.
writes preds_m13.npz (ask -> (draws, 50, 7) left arm) and feats.npz.
"""
import json
import os
import sys
import time
from pathlib import Path

DEVICE = os.environ.get('CAUSAL_DEVICE', 'cpu')
if DEVICE == 'cpu':
    os.environ['CUDA_VISIBLE_DEVICES'] = ''  # the GPU belongs to the running training chain
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import common as K  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402
from lerobot.configs.policies import PreTrainedConfig  # noqa: E402
from lerobot.policies.factory import make_pre_post_processors  # noqa: E402
from lerobot.policies.smolvla.modeling_smolvla import SmolVLAPolicy  # noqa: E402

torch.set_num_threads(8)
PROMPT = 'bin the green bottle'
SG = K.FT / 'sg2_1223'
MODELS = dict(real='runs/smolvla_1223_s2', e0='plan/runs/smolvla_e0_base_s2', e6='plan/runs/smolvla_e6_more_realbase_s2')
DRAWS = 8
CAMS = K.CAMS

E = np.load(HERE / 'eps.npz')
META = json.loads((HERE / 'eps.json').read_text())
CACHE = {}


def load(name):
    path = str(SG / MODELS[name] / 'checkpoints/008000/pretrained_model')
    config = PreTrainedConfig.from_pretrained(path)
    config.device = DEVICE
    policy = SmolVLAPolicy.from_pretrained(path, config=config).eval()
    pre, post = make_pre_post_processors(policy.config, pretrained_path=path,
                                         preprocessor_overrides={'device_processor': {'device': DEVICE}})
    wrap_vision(policy)
    return policy, pre, post


def wrap_vision(policy):
    """Cache image embeddings by content; keep the pooled vision-encoder output (before the connector) as well."""
    model = policy.model.vlm_with_expert
    original = model.embed_image
    vlm = model.get_vlm_model()
    seen = {}
    vlm.vision_model.register_forward_hook(lambda m, i, o: seen.__setitem__('v', o.last_hidden_state))

    def embed(image):
        out = []
        for one in image:
            key = hash(one.cpu().numpy().tobytes())
            if key not in CACHE:
                emb = original(one[None])
                tokens = seen['v'][0].float()
                side = int(round(tokens.shape[0] ** 0.5))
                grid = tokens.reshape(side, side, -1).permute(2, 0, 1)[None]
                pooled = torch.nn.functional.adaptive_avg_pool2d(grid, 8)
                CACHE[key] = (emb, pooled.flatten().cpu().numpy().astype(np.float16))
            out.append(CACHE[key][0])
        return torch.cat(out)

    model.embed_image = embed


@torch.no_grad()
def run(policy, pre, post, images, state, noise, keep=None):
    """(draws, 50, 7) left-arm chunk; one prefix pass, then the expert for every noise draw."""
    batch = {'observation.images.' + c: torch.from_numpy(images[c].copy()).permute(2, 0, 1)[None].float() / 255 for c in CAMS}
    batch['observation.state'] = torch.from_numpy(np.asarray(state, np.float32))[None]
    batch['task'] = [PROMPT]
    batch = pre(batch)
    model = policy.model
    imgs, masks = policy.prepare_images(batch)
    embs, pad, att = model.embed_prefix(imgs, masks, batch['observation.language.tokens'],
                                        batch['observation.language.attention_mask'], state=policy.prepare_state(batch))
    from lerobot.policies.smolvla.modeling_smolvla import make_att_2d_masks
    (prefix_out, _), cache = model.vlm_with_expert.forward(
        attention_mask=make_att_2d_masks(pad, att), position_ids=torch.cumsum(pad, 1) - 1, past_key_values=None,
        inputs_embeds=[embs, None], use_cache=True)
    if keep is not None:
        per = model.vlm_with_expert.embed_image(imgs[0]).shape[1]
        step = per + (2 + 1 if model.add_image_special_tokens else 0)
        first = 2 if model.add_image_special_tokens else 0
        index = [k * step + first + j for k in range(len(CAMS)) for j in range(per)]
        keep['per'] = per
        keep['lm_out'] = prefix_out[0, index].float().numpy().astype(np.float16)
        layers = cache.layers if hasattr(cache, 'layers') else None
        values = [l.values for l in layers if l is not None and getattr(l, 'values', None) is not None] if layers \
            else list(cache.value_states)
        keep['lm_v'] = np.stack([v[0][..., index, :].permute(1, 0, 2).flatten(1).float().numpy() if v.dim() == 4
                                 else v[0, index].float().numpy() for v in values]).astype(np.float16)
    draws = len(noise)
    cache.batch_repeat_interleave(draws)
    pad = pad.repeat(draws, 1)
    x = noise.to(embs.device)
    steps = policy.config.num_steps
    last = {}
    hook = model.action_out_proj.register_forward_pre_hook(lambda m, i: last.__setitem__('h', i[0]))
    for s in range(steps):
        t = torch.full((draws,), 1.0 - s / steps, device=x.device)
        v = model.denoise_step(x_t=x, prefix_pad_masks=pad, past_key_values=cache, timestep=t)
        x = x - v / steps
    hook.remove()
    if keep is not None:
        keep['expert'] = last['h'].mean(0).float().numpy().astype(np.float16)  # (50, width), mean over draws
    return post(x[:, :, :16])[:, :, :7].float().cpu().numpy()


def noise_for(policy):
    out = []
    for d in range(DRAWS):
        torch.manual_seed(1234 + d)
        out.append(policy.model.sample_noise((1, policy.config.chunk_size, policy.config.max_action_dim), 'cpu'))
    return torch.cat(out)


def held_asks():
    """M1: {ask: (images, state)} for real, all-sim, one-camera-sim and another episode's real images."""
    sim = np.load(HERE / 'sim.npz')
    held = [n for n, m in META.items() if m['split'] == 'held']
    for i, name in enumerate(held):
        m = META[name]
        for lead in (49, 75, 100):
            if '%s/%d/head' % (name, lead) not in E:
                continue
            state = E[name + '/state'][m['grasp'] - lead]
            real = {c: E['%s/%d/%s' % (name, lead, c)] for c in CAMS}
            fake = {c: sim['m1/%s/%d/%s' % (name, lead, c)] for c in CAMS}
            variants = dict(real=real, sim=fake, **{'sim_' + c: {**real, c: fake[c]} for c in CAMS})
            moved = np.load(HERE / 'sim_px.npz')
            matched = {c: moved['m1/%s/%d/%s' % (name, lead, c)] for c in CAMS}  # bottle matched in head pixels
            variants.update(px=matched, px_head={**real, 'head': matched['head']})
            if lead == 49:
                # same day, so the other episode differs mainly in the bottle and box places
                same = [n for n in held if META[n]['day'] == m['day']]
                other = same[(same.index(name) + 1) % len(same)]
                variants['other'] = {c: E['%s/%d/%s' % (other, lead, c)] for c in CAMS}
            for variant, images in variants.items():
                yield 'm1/%s/%d/%s' % (name, lead, variant), images, state


def moved_asks():
    """M3: bottle at the chosen places, with the day's mean state before the grasp or the dataset mean state."""
    sim = np.load(HERE / 'sim.npz')
    places = json.loads((HERE / 'places.json').read_text())
    n = len(places['inside']) + len(places['outside'])
    for day, v in places['days'].items():
        for i in range(n):
            images = {c: sim['m3/%s/%d/%s' % (day, i, c)] for c in CAMS}
            yield 'm3/%s/%d/armstate' % (day, i), images, v['state']
            yield 'm3/%s/%d/meanstate' % (day, i), images, places['dataset_mean_state']


def m13():
    asks = list(held_asks()) + list(moved_asks())
    print(len(asks), 'asks', flush=True)
    path = HERE / 'preds_m13.npz'
    out = dict(np.load(path)) if path.exists() else {}
    for name in MODELS:
        policy, pre, post = load(name)
        noise = noise_for(policy)
        started = time.time()
        for i, (ask, images, state) in enumerate(asks):
            if name + '|' + ask in out:
                continue
            out[name + '|' + ask] = run(policy, pre, post, images, state, noise).astype(np.float32)
            if i % 50 == 0:
                print(name, i, '%.0f s' % (time.time() - started), flush=True)
                np.savez(path, **out)
        np.savez(path, **out)
        del policy


def m2():
    """Features at each stage for every episode at 'first' and 49 frames before the grasp."""
    out, vlm = {}, {}
    names = [n for n, m in META.items() if m['grasp'] is not None and m['grasp'] >= 49]
    frames = {s: K.Frames(s) for s in ('train', 'held')}
    samples = {}
    for name in names:
        m = META[name]
        for moment, index in (('first', 0), ('g49', m['grasp'] - 49)):
            s = frames[m['split']](m['ep'], index)
            images = {c: (s['observation.images.' + c] * 255).round().byte().permute(1, 2, 0).numpy() for c in CAMS}
            samples['%s/%s' % (name, moment)] = (images, E[name + '/state'][index])
    print(len(samples), 'samples', flush=True)
    for model_name in MODELS:
        policy, pre, post = load(model_name)
        noise = noise_for(policy)[:4]
        weights = {k: v for k, v in policy.state_dict().items() if '.vlm.' in k}
        if vlm:
            print(model_name, 'VLM weights identical to real:', all(torch.equal(vlm[k], v) for k, v in weights.items()), len(weights))
        else:
            vlm = {k: v.clone() for k, v in weights.items()}
        started = time.time()
        for i, (key, (images, state)) in enumerate(samples.items()):
            keep = {}
            chunk = run(policy, pre, post, images, state, noise, keep)
            out['%s|%s|expert' % (model_name, key)] = keep['expert']
            out['%s|%s|chunk' % (model_name, key)] = chunk.mean(0).astype(np.float32)
            if model_name == 'real':  # frozen stages: the same for every model
                out['all|%s|lm_v' % key] = keep['lm_v']
                out['all|%s|lm_out' % key] = keep['lm_out']
                batch = {'observation.images.' + c: torch.from_numpy(images[c].copy()).permute(2, 0, 1)[None].float() / 255 for c in CAMS}
                batch['observation.state'] = torch.zeros(1, 16)
                batch['task'] = [PROMPT]
                imgs, _ = policy.prepare_images(pre(batch))
                keys = [hash(x[0].numpy().tobytes()) for x in imgs]
                out['all|%s|connector' % key] = np.stack([CACHE[k][0][0].float().numpy() for k in keys]).astype(np.float16)
                out['all|%s|vision' % key] = np.stack([CACHE[k][1] for k in keys])
            if i % 40 == 0:
                print(model_name, i, '%.0f s' % (time.time() - started), flush=True)
        del policy
    np.savez(HERE / 'feats.npz', **out)


if __name__ == '__main__':
    dict(m13=m13, m2=m2)[sys.argv[1]]()
