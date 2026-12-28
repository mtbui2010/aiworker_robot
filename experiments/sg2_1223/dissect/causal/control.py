"""Controls for M1 and M3 (lerobot05 python, CPU): loop equivalence, training sim frames against clean renders, and the
held-out images with the arm state taken away. writes preds_ctrl.npz and prints the tables.
"""
import json

import numpy as np
import predict as P
import torch
from fk_sg2 import tip_cm
from lerobot.datasets.lerobot_dataset import LeRobotDataset

HERE = P.HERE
norm = lambda v: np.linalg.norm(v, axis=-1)  # noqa: E731
DATA = next((P.K.FT / 'data_room2_1224/lerobot').iterdir())
info = json.loads((HERE / 'sim_ctrl.json').read_text())
ctrl = np.load(HERE / 'sim_ctrl.npz')
places = json.loads((HERE / 'places.json').read_text())
sim = np.load(HERE / 'sim.npz')
held = [n for n, m in P.META.items() if m['split'] == 'held']

data = LeRobotDataset('local/' + DATA.name, root=DATA, video_backend='pyav')
first = {}
for i, e in enumerate(data.hf_dataset['episode_index']):
    first.setdefault(int(e), i)
asks = []
for key, m in info.items():
    sample = data[first[int(key)] + m['grasp'] - 49]
    images = dict(train={c: (sample['observation.images.' + c] * 255).round().byte().permute(1, 2, 0).numpy() for c in P.CAMS},
                  clean={c: ctrl['%s/%s' % (key, c)] for c in P.CAMS})
    states = dict(own=ctrl[key + '/state'][m['grasp'] - 49], dayarm=places['days'][m['day']]['state'],
                  meanstate=places['dataset_mean_state'])
    for kind, img in images.items():
        for cond, state in states.items():
            if cond == 'own' or kind == 'clean':
                asks.append(('ctl/%s/%s/%s' % (key, kind, cond), img, state))
for name in held:
    m = P.META[name]
    images = dict(real={c: P.E['%s/49/%s' % (name, c)] for c in P.CAMS},
                  sim={c: sim['m1/%s/49/%s' % (name, c)] for c in P.CAMS})
    for kind, img in images.items():
        asks.append(('held/%s/%s/dayarm' % (name, kind), img, places['days'][m['day']]['state']))
        asks.append(('held/%s/%s/meanstate' % (name, kind), img, places['dataset_mean_state']))

preds = {}
for model in P.MODELS:
    policy, pre, post = P.load(model)
    noise = P.noise_for(policy)
    if model == 'real':  # my one-prefix loop against the library's own call
        key, images, state = asks[0]
        batch = {'observation.images.' + c: torch.from_numpy(images[c].copy()).permute(2, 0, 1)[None].float() / 255 for c in P.CAMS}
        batch['observation.state'] = torch.from_numpy(np.asarray(state, np.float32))[None]
        batch['task'] = [P.PROMPT]
        with torch.no_grad():
            lib = post(policy.predict_action_chunk(pre(batch), noise=noise[:1]))[0, :, :7].float().numpy()
        mine = P.run(policy, pre, post, images, state, noise[:1])[0]
        print('loop check: max joint difference %.6f rad' % np.abs(lib - mine).max(), flush=True)
    for i, (key, images, state) in enumerate(asks):
        preds[model + '|' + key] = P.run(policy, pre, post, images, state, noise).astype(np.float32)
        if i % 50 == 0:
            print(model, i, len(asks), flush=True)
    np.savez(HERE / 'preds_ctrl.npz', **preds)
    del policy


def tip(model, key):
    return tip_cm('l', preds[model + '|' + key][:, 49]).mean(0)


def slope(pred, truth, groups):
    """Share of the displacement followed (xy), each day about its own mean."""
    pred, truth = pred[:, :2].copy(), truth[:, :2].copy()
    for g in set(groups):
        sel = np.array(groups) == g
        pred[sel] -= pred[sel].mean(0)
        truth[sel] -= truth[sel].mean(0)
    return float((pred * truth).sum() / (truth ** 2).sum())


print('\n== training sim frames (co-trained models saw these; real-only did not), lead 49')
truth = np.stack([tip_cm('l', ctrl[k + '/action'][m['grasp'], :7]) for k, m in info.items()])
days = [m['day'] for m in info.values()]
for model in P.MODELS:
    for kind, cond in (('train', 'own'), ('clean', 'own'), ('clean', 'dayarm'), ('clean', 'meanstate')):
        out = np.stack([tip(model, 'ctl/%s/%s/%s' % (k, kind, cond)) for k in info])
        print('%-4s %-6s %-9s n=%d err %.2f cm | follow %.2f' % (model, kind, cond, len(info), norm(out - truth).mean(),
                                                              slope(out, truth, days)))
    shift = [norm(tip(model, 'ctl/%s/train/own' % k) - tip(model, 'ctl/%s/clean/own' % k)) for k in info]
    print('%-4s shift train frame vs clean render %.2f cm' % (model, np.mean(shift)))
print('\n== held-out, lead 49: follow of the recorded hand when the arm state is taken away')
truth = np.stack([tip_cm('l', P.E[n + '/action'][P.META[n]['grasp'], :7]) for n in held])
days = [P.META[n]['day'] for n in held]
for model in P.MODELS:
    for kind in ('real', 'sim'):
        for cond in ('dayarm', 'meanstate'):
            out = np.stack([tip(model, 'held/%s/%s/%s' % (n, kind, cond)) for n in held])
            print('%-4s %-4s %-9s err %.2f cm | follow %.2f' % (model, kind, cond, norm(out - truth).mean(), slope(out, truth, days)))
