"""Repeat of M2 and M3 (with M3b and the controls) on training seed 1 of the three SmolVLA models. CPU only.

Same samples, places, states and noise draws as the seed 2 run; images come from the files that run made.
writes preds_s1_<model>.npz (M3, M3b, controls) and feats_s1_<model>.npz (expert states and chunks of M2).
"""
import json

import numpy as np
import predict as P
from lerobot.datasets.lerobot_dataset import LeRobotDataset

HERE = P.HERE
P.MODELS = dict(real='runs/smolvla_1223_s1', e0='plan/runs/smolvla_e0_base_s1', e6='plan/runs/smolvla_e6_more_realbase_s1')

places = json.loads((HERE / 'places.json').read_text())
states_m3b = json.loads((HERE / 'm3b.json').read_text())
info = json.loads((HERE / 'sim_ctrl.json').read_text())
sim, early, ctrl = (np.load(HERE / f) for f in ('sim.npz', 'sim_m3b.npz', 'sim_ctrl.npz'))
held = [n for n, m in P.META.items() if m['split'] == 'held']


def as_images(sample):
    return {c: (sample['observation.images.' + c] * 255).round().byte().permute(1, 2, 0).numpy() for c in P.CAMS}


def moved_and_control_asks():
    """{key: (images, state)} with the same keys as preds_m13 / preds_m3b / preds_ctrl."""
    asks = {}
    for day, v in places['days'].items():
        for i in range(len(places['inside']) + len(places['outside'])):
            images = {c: sim['m3/%s/%d/%s' % (day, i, c)] for c in P.CAMS}
            asks['m3/%s/%d/armstate' % (day, i)] = (images, v['state'])
            asks['m3/%s/%d/meanstate' % (day, i)] = (images, places['dataset_mean_state'])
            asks['m3b/%s/%d' % (day, i)] = ({c: early['%s/%d/%s' % (day, i, c)] for c in P.CAMS}, states_m3b[day])
    root = next((P.K.FT / 'data_room2_1224/lerobot').iterdir())
    data = LeRobotDataset('local/' + root.name, root=root, video_backend='pyav')
    first = {}
    for i, e in enumerate(data.hf_dataset['episode_index']):
        first.setdefault(int(e), i)
    for key, m in info.items():
        images = dict(train=as_images(data[first[int(key)] + m['grasp'] - 49]),
                      clean={c: ctrl['%s/%s' % (key, c)] for c in P.CAMS})
        asks['ctl/%s/train/own' % key] = (images['train'], ctrl[key + '/state'][m['grasp'] - 49])
        for cond, state in (('own', ctrl[key + '/state'][m['grasp'] - 49]), ('dayarm', places['days'][m['day']]['state']),
                            ('meanstate', places['dataset_mean_state'])):
            asks['ctl/%s/clean/%s' % (key, cond)] = (images['clean'], state)
    for name in held:
        m = P.META[name]
        images = dict(real={c: P.E['%s/49/%s' % (name, c)] for c in P.CAMS},
                      sim={c: sim['m1/%s/49/%s' % (name, c)] for c in P.CAMS})
        for kind, img in images.items():
            asks['held/%s/%s/dayarm' % (name, kind)] = (img, places['days'][m['day']]['state'])
            asks['held/%s/%s/meanstate' % (name, kind)] = (img, places['dataset_mean_state'])
    return asks


def feature_samples():
    frames = {s: P.K.Frames(s) for s in ('train', 'held')}
    out = {}
    for name, m in P.META.items():
        if m['grasp'] is None or m['grasp'] < 49:
            continue
        for moment, index in (('first', 0), ('g49', m['grasp'] - 49)):
            out['%s/%s' % (name, moment)] = (as_images(frames[m['split']](m['ep'], index)), P.E[name + '/state'][index])
    return out


asks, samples = moved_and_control_asks(), feature_samples()
print(len(asks), 'asks,', len(samples), 'feature samples', flush=True)
for model in P.MODELS:
    policy, pre, post = P.load(model)
    noise = P.noise_for(policy)
    feats = {}
    for i, (key, (images, state)) in enumerate(samples.items()):
        keep = {}
        chunk = P.run(policy, pre, post, images, state, noise[:4], keep)
        feats['%s|expert' % key], feats['%s|chunk' % key] = keep['expert'], chunk.mean(0).astype(np.float32)
        if i % 60 == 0:
            print(model, 'features', i, flush=True)
    np.savez(HERE / ('feats_s1_%s.npz' % model), **feats)
    preds = {}
    for i, (key, (images, state)) in enumerate(asks.items()):
        preds[key] = P.run(policy, pre, post, images, state, noise).astype(np.float32)
        if i % 100 == 0:
            print(model, 'asks', i, flush=True)
    np.savez(HERE / ('preds_s1_%s.npz' % model), **preds)
    print(model, 'done', flush=True)
    del policy
