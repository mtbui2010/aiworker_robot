"""Tables of T2 to T5 and the T5 figure (numpy and PIL only). Positions are cm in arm_base_link (x forward, y left)."""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
OUT = Path(__file__).resolve().parent
DISSECT = OUT.parent
sys.path.insert(0, __import__('os').path.expandvars('$FT_ROOT/analysis'))

import numpy as np  # noqa: E402
from fk_sg2 import tip_cm  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

E = np.load(DISSECT / 'causal/eps.npz')
META = json.loads((DISSECT / 'causal/eps.json').read_text())
MATCH = json.loads((DISSECT / 'causal/match.json').read_text())
PLACES = json.loads((DISSECT / 'causal/places.json').read_text())
FACTS = json.loads((DISSECT / 'grasp_error/meta.json').read_text())['facts']
T2 = json.loads((OUT / 't2.json').read_text())
T3 = json.loads((OUT / 't3.json').read_text())
PRED = {}
for key, value in np.load(OUT / 'preds_all.npz').items():
    name, draw, ask = key.split('|')
    model, seed = name.split('_s')
    PRED.setdefault((int(seed), model, ask), []).append(value)
MODELS = ('real', 'e0', 'e6')
SEEDS = (1, 2)
HELD = list(T3)
# the causal study asked the unedited held-out frames with 8 draws (draw 0 = the noise used here)
FULL = np.load(DISSECT / 'causal/preds_m1_fit.npz')
for seed in SEEDS:
    for model in MODELS:
        for name in HELD:
            PRED.setdefault((seed, model, 't3/%s/none' % name), [FULL['%d/%s/%s/49/real' % (seed, model, name)][0]])


def full_tip(seed, model, name):
    return tip_cm('l', FULL['%d/%s/%s/49/real' % (seed, model, name)][:, 49]).mean(0)


def full_error(seed, model, name):
    return norm(full_tip(seed, model, name) - target(name, META[name]['grasp']))
rng = np.random.default_rng(0)
norm = lambda v: np.linalg.norm(v, axis=-1)  # noqa: E731
_TIPS = {}


def tip(seed, model, ask, step=49):
    key = (seed, model, ask, step)
    if key not in _TIPS:
        _TIPS[key] = tip_cm('l', np.stack(PRED[seed, model, ask])[:, step]).mean(0)  # mean over noise draws
    return _TIPS[key]


def target(name, frame):
    return tip_cm('l', E[name + '/action'][frame, :7])


def boot(values):
    values = np.asarray(values, float)
    means = values[rng.integers(len(values), size=(5000, len(values)))].mean(1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return '%+.2f [%+.2f, %+.2f]' % (values.mean(), lo, hi)


def t2():
    print('== T2 (sim): share of the demos A-B difference, xy; n pairs = %d, mean bottle distance %.1f cm' % (
        len(T2['pairs']), np.mean([p['cm'] for p in T2['pairs']])))
    for lead in list(T2['leads']) + ['start']:
        for model in MODELS:
            corner = 's' if lead == 'start' else 'a'
            seeds = [s for s in SEEDS if all((s, model, 't2/%d/%s/%s/b' % (i, lead, corner)) in PRED for i in range(len(T2['pairs'])))]
            if not seeds:
                continue
            num, den, hands = [], [], []
            for i, pair in enumerate(T2['pairs']):
                g = {x: META[pair[x]]['grasp'] for x in 'ab'}
                if lead == 'start':
                    step, u = 49, (target(pair['a'], g['a']) - target(pair['b'], g['b']))[:2]
                else:
                    step = min(lead, 49)
                    u = (target(pair['a'], g['a'] - lead + step) - target(pair['b'], g['b'] - lead + step))[:2]
                effects = []
                for seed in seeds:
                    def at(arm, b):
                        return tip(seed, model, 't2/%d/%s/%s/%s' % (i, lead, arm, b), step)[:2]
                    if lead == 'start':
                        effects.append([np.zeros(2), at('s', 'a') - at('s', 'b')])
                    else:
                        effects.append([(at('a', 'a') - at('b', 'a') + at('a', 'b') - at('b', 'b')) / 2,
                                        (at('a', 'a') - at('a', 'b') + at('b', 'a') - at('b', 'b')) / 2])
                num.append(np.mean(effects, axis=0) @ u)
                den.append(u @ u)
                hands.append(norm(u))
            num, den = np.array(num), np.array(den)
            picks = rng.integers(len(den), size=(5000, len(den)))
            a, b = (num[:, k].sum() / den.sum() for k in (0, 1))
            boots = num[picks].sum(1) / den[picks].sum(1)[:, None]
            share = boots[:, 0] / boots.sum(1)
            line = 'seeds ' + str(seeds) + ' lead %-5s %-4s |A-B| %.1f cm | arm %.2f [%.2f, %.2f] bottle %.2f [%.2f, %.2f] matched %.2f' % (
                lead, model, np.mean(hands), a, *np.percentile(boots[:, 0], [2.5, 97.5]), b,
                *np.percentile(boots[:, 1], [2.5, 97.5]), a + b)
            if lead != 'start':
                line += ' | arm share %.2f [%.2f, %.2f]' % (a / (a + b), *np.percentile(share, [2.5, 97.5]))
            print(line)


def held_target(name):
    return target(name, META[name]['grasp'])


def held_error(seed, model, name, edit='none'):
    return norm(tip(seed, model, 't3/%s/%s' % (name, edit)) - held_target(name))


def t3():
    real_error = np.array([np.mean([full_error(s, 'real', n) for s in SEEDS]) for n in HELD])
    worst = np.argsort(real_error)[::-1][:5]
    rest = [i for i in range(len(HELD)) if i not in worst]
    print('\n== T3 (real held-out, lead 49), n = %d; largest-error 5: %s' % (
        len(HELD), [(HELD[i], round(float(real_error[i]), 1)) for i in worst]))
    print('mean area of image hidden:', {k: round(float(np.mean([v['area'][k] for v in T3.values()])), 3) for k in T3[HELD[0]]['area']})
    print('share of control patch on wanted ground:', {k: round(float(np.mean([v['share_kept'][k] for v in T3.values()])), 2)
                                                       for k in ('bottle', 'arm', 'ring')})
    edits = ('bottle', 'bottle_ctrl', 'arm', 'arm_ctrl', 'ring', 'ring_ctrl', 'table', 'background',
             'grey_head', 'grey_wrist_l', 'grey_wrist_r')
    for model in MODELS:
        print('-- %s: error with nothing hidden %.2f cm (worst5 %.2f, others %.2f)' % (
            model, *(np.mean([[held_error(s, model, HELD[i]) for s in SEEDS] for i in idx])
                     for idx in (range(len(HELD)), worst, rest))))
        moves, changes = {}, {}
        for edit in edits:
            seeds = [s for s in SEEDS if all((s, model, 't3/%s/%s' % (n, edit)) in PRED for n in HELD)]
            if not seeds:
                continue
            moves[edit] = np.array([np.mean([norm(tip(s, model, 't3/%s/%s' % (n, edit)) - tip(s, model, 't3/%s/none' % n))
                                             for s in seeds]) for n in HELD])
            changes[edit] = np.array([np.mean([held_error(s, model, n, edit) - held_error(s, model, n) for s in seeds]) for n in HELD])
            print('   %-13s seeds %s moves %.2f cm (worst5 %.2f, others %.2f) | error change %s (worst5 %+.2f)' % (
                edit, seeds, moves[edit].mean(), moves[edit][worst].mean(), moves[edit][rest].mean(), boot(changes[edit]),
                changes[edit][worst].mean()))
        for edit in ('bottle', 'arm', 'ring'):
            if edit in moves and edit + '_ctrl' in moves:
                diff = moves[edit] - moves[edit + '_ctrl']
                print('   %-6s minus its control: moves %s (worst5 %+.2f, others %+.2f)' % (
                    edit, boot(diff), diff[worst].mean(), diff[rest].mean()))


def pixel(name):
    return np.array(FACTS[name]['blob'])


def design(px):
    xy = (np.atleast_2d(px) - [424, 240]) / 100
    return np.stack([np.ones(len(xy)), xy[:, 0], xy[:, 1], xy[:, 0] ** 2, xy[:, 1] ** 2, xy[:, 0] * xy[:, 1]], 1)


def t4():
    rows = []
    for name in HELD:
        day = META[name]['day']
        train = [n for n, m in META.items() if m['split'] == 'train' and m['day'] == day and m['grasp'] is not None
                 and m['grasp'] >= 49 and FACTS.get(n, {}).get('blob')]
        px = np.array([pixel(n) for n in train])
        y = np.array([held_target(n) for n in train])
        dist = norm(px - pixel(name))
        coef = np.linalg.lstsq(design(px), y, rcond=None)[0]
        rows.append(dict(true=held_target(name), nn=y[dist.argmin()], fit=(design(pixel(name)) @ coef)[0], mean=y.mean(0),
                         nn_px=dist.min()))
    true, nn, fit, mean = (np.array([r[k] for r in rows]) for k in ('true', 'nn', 'fit', 'mean'))
    print('\n== T4 (held-out, grasp place, 3D cm), n = %d, nearest train bottle %.0f px (median)' % (
        len(rows), np.median([r['nn_px'] for r in rows])))
    print('lookup errors: nearest demo %.2f | quadratic fit %.2f | train mean %.2f | |NN - true| median %.2f' % (
        norm(nn - true).mean(), norm(fit - true).mean(), norm(mean - true).mean(), np.median(norm(nn - true))))
    for model in MODELS:
        pred = np.array([np.mean([full_tip(s, model, n) for s in SEEDS], 0) for n in HELD])
        each = np.mean([[full_error(s, model, n) for n in HELD] for s in SEEDS])
        line = nn - true
        t = ((pred - true) * line).sum(1) / (line ** 2).sum(1)
        pooled = ((pred - true) * line).sum() / (line ** 2).sum()
        shrink = ((pred - mean) * (true - mean)).sum() / ((true - mean) ** 2).sum()
        print('%-4s err %.2f (single seed) | to true %.2f, to NN %.2f, to fit %.2f | t pooled %.2f median %.2f | closer to NN than to '
              'true %d/%d | closer to fit than NN %d/%d | follow from train mean %.2f | err - NN err %s' % (
                  model, each, norm(pred - true).mean(), norm(pred - nn).mean(), norm(pred - fit).mean(), pooled, np.median(t),
                  (norm(pred - nn) < norm(pred - true)).sum(), len(rows), (norm(pred - fit) < norm(pred - nn)).sum(), len(rows),
                  shrink, boot(norm(pred - true) - norm(nn - true))))


def t5():
    xy = np.array([MATCH[n]['bottle'] for n in HELD]) * 100  # world x forward, y left
    train = {n: np.array(v) * 100 for n, v in PLACES['real_train'].items()}
    tr = np.array(list(train.values()))
    signed = {m: np.array([np.mean([full_tip(s, m, n) - held_target(n) for s in SEEDS], 0) for n in HELD]) for m in MODELS}
    pooled = np.mean(list(signed.values()), axis=0)
    size = np.mean([[[full_error(s, m, n) for n in HELD] for s in SEEDS] for m in MODELS], axis=(0, 1))
    near = np.array([(norm(tr - p) < 6).sum() for p in xy])
    print('\n== T5 (map), n = %d held-out, %d train places; depth x %.0f..%.0f, side y %.0f..%.0f cm' % (
        len(HELD), len(tr), tr[:, 0].min(), tr[:, 0].max(), tr[:, 1].min(), tr[:, 1].max()))
    for axis, name in enumerate(('depth (+ = too far forward)', 'side (+ = too far left)', 'height (+ = too high)')):
        v = pooled[:, axis]
        print('signed %-28s mean %+.2f se %.2f | mean |.| %.2f | R only %+.2f' % (
            name, v.mean(), v.std(ddof=1) / np.sqrt(len(v)), np.abs(v).mean(), signed['real'][:, axis].mean()))
    print('corr(error, train demos within 6 cm) %.2f | corr(err, depth) %.2f | corr(err, side) %.2f' % (
        np.corrcoef(near, size)[0, 1], np.corrcoef(xy[:, 0], size)[0, 1], np.corrcoef(xy[:, 1], size)[0, 1]))
    q = np.percentile(tr, [33, 67], axis=0)
    for axis, labels in ((0, ('near', 'middle', 'far')), (1, ('right', 'centre', 'left'))):
        for k, label in enumerate(labels):
            sel = np.digitize(xy[:, axis], q[:, axis]) == k
            tsel = np.digitize(tr[:, axis], q[:, axis]) == k
            if sel.any():
                print('  %-6s held n=%d err %.2f vs rest %.2f | signed xyz %s | train demos %d' % (
                    label, sel.sum(), size[sel].mean(), size[~sel].mean(), pooled[sel].mean(0).round(1), tsel.sum()))
    for n, p, e, s, c in sorted(zip(HELD, xy, size, pooled, near), key=lambda r: -r[2]):
        print('  %-7s bottle x %.0f y %.0f  err %.1f  signed %s  train<6cm %d' % (n, p[0], p[1], e, s.round(1), c))
    figure(xy, tr, pooled, size, q)


def figure(xy, tr, pooled, size, q):
    big = ImageFont.load_default(size=18)
    small = ImageFont.load_default(size=13)
    img = Image.new('RGB', (1400, 760), 'white')
    d = ImageDraw.Draw(img)
    lo, hi = np.minimum(tr.min(0), xy.min(0)) - 6, np.maximum(tr.max(0), xy.max(0)) + 6
    scale = min(620 / (hi[1] - lo[1]), 620 / (hi[0] - lo[0]))

    def top(p):  # the robot is below the panel: forward is up, its left is left
        return 70 + (hi[1] - p[1]) * scale, 70 + (hi[0] - p[0]) * scale

    d.text((70, 20), 'Table from above: held-out error arrows (true -> predicted, drawn 2x)', fill='black', font=big)
    d.rectangle([70, 70, 70 + (hi[1] - lo[1]) * scale, 70 + (hi[0] - lo[0]) * scale], outline='black')
    for v in np.arange(np.ceil(lo[0] / 5) * 5, hi[0], 5):
        d.text((30, top((v, hi[1]))[1] - 7), '%d' % v, fill='black', font=small)
    for v in np.arange(np.ceil(lo[1] / 10) * 10, hi[1], 10):
        d.text((top((lo[0], v))[0] - 8, 75 + (hi[0] - lo[0]) * scale), '%d' % v, fill='black', font=small)
    d.text((70, 100 + (hi[0] - lo[0]) * scale), 'sideways y (cm, + = robot left)      vertical axis: depth x (cm, forward)',
           fill='black', font=small)
    for p in tr:
        x, y = top(p)
        d.ellipse([x - 3, y - 3, x + 3, y + 3], fill=(150, 150, 150))
    for p, v, e in zip(xy, pooled, size):
        x0, y0 = top(p)
        x1, y1 = top(p + 2 * v[:2])
        colour = (200, 30, 30) if e >= 6 else (230, 140, 0) if e >= 4 else (30, 140, 60)
        d.line([x0, y0, x1, y1], fill=colour, width=3)
        d.ellipse([x1 - 3, y1 - 3, x1 + 3, y1 + 3], fill=colour)
        d.ellipse([x0 - 6, y0 - 6, x0 + 6, y0 + 6], outline=colour, width=2)
        d.text((x0 + 8, y0 - 14), '%.1f' % e, fill=colour, font=small)
    d.text((70, 725), 'grey = training demos; circle = held-out bottle; number = 3D error cm (green < 4, orange < 6, red >= 6)',
           fill='black', font=small)
    for row, (axis, title, xlabel) in enumerate(((0, 'Signed depth error (+ = too far)', 'bottle depth x (cm)'),
                                                 (1, 'Signed sideways error (+ = too far left)', 'bottle sideways y (cm)'))):
        left, up, w, h = 800, 70 + row * 340, 560, 250
        span = max(8.0, np.abs(pooled[:, :2]).max() + 1)
        d.text((left, up - 30), title, fill='black', font=big)
        d.rectangle([left, up, left + w, up + h], outline='black')
        d.line([left, up + h / 2, left + w, up + h / 2], fill=(180, 180, 180))
        for v in (-span, 0, span):
            d.text((left - 40, up + h / 2 - v / span * h / 2 - 7), '%+.0f' % v, fill='black', font=small)
        for v in np.arange(np.ceil(lo[axis] / 10) * 10, hi[axis], 10):
            x = left + (v - lo[axis]) / (hi[axis] - lo[axis]) * w
            d.text((x - 8, up + h + 4), '%d' % v, fill='black', font=small)
        d.text((left + 180, up + h + 22), xlabel + ', error in cm', fill='black', font=small)
        for p, v in zip(xy, pooled):
            x = left + (p[axis] - lo[axis]) / (hi[axis] - lo[axis]) * w
            y = up + h / 2 - v[axis] / span * h / 2
            d.ellipse([x - 5, y - 5, x + 5, y + 5], fill=(40, 90, 200))
    img.save(OUT / 't5_map.png')


if __name__ == '__main__':
    t2()
    t3()
    t4()
    t5()
