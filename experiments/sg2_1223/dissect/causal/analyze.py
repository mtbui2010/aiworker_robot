"""Step 3 (lerobot05 python, numpy only): the numbers of M1, M3 and, when feats.npz exists, M2. writes results.json."""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, __import__('os').path.expandvars('$FT_ROOT/analysis'))

import numpy as np  # noqa: E402
from fk_sg2 import tip_cm  # noqa: E402

E = np.load(HERE / 'eps.npz')
META = json.loads((HERE / 'eps.json').read_text())
MODELS = ('real', 'e0', 'e6')
HELD = [n for n, m in META.items() if m['split'] == 'held']
TRAIN = [n for n, m in META.items() if m['split'] == 'train' and m['grasp'] is not None and m['grasp'] >= 49]
rng = np.random.default_rng(0)
norm = lambda v: np.linalg.norm(v, axis=-1)  # noqa: E731
RESULT = {}


def target(name, frame):
    a = E[name + '/action']
    return tip_cm('l', a[min(frame, len(a) - 1), :7])


def ci(values):
    values = np.asarray(values)
    means = values[rng.integers(len(values), size=(4000, len(values)))].mean(1)
    return '%.2f [%.2f, %.2f]' % (values.mean(), *np.percentile(means, [2.5, 97.5]))


def m1(preds):
    print('\n== M1: hand at chunk step 49 (cm); shift = |prediction with sim images - with real images|, same state and noise')
    for lead in (49, 75, 100):
        names = [n for n in HELD if 'real|m1/%s/%d/real' % (n, lead) in preds]
        for model in MODELS:
            def tips(variant):
                return np.stack([tip_cm('l', preds['%s|m1/%s/%d/%s' % (model, n, lead, variant)][:, 49]) for n in names])
            truth = np.stack([target(n, META[n]['grasp'] - lead + 49) for n in names])
            real = tips('real')
            row = dict(n=len(names), err_real=float(norm(real.mean(1) - truth).mean()),
                       seed_split=float(norm(real[:, :4].mean(1) - real[:, 4:].mean(1)).mean()),
                       single_draw=float(norm(real - real.mean(1, keepdims=True)).mean()))
            text = 'lead %-3d %-4s n=%d err(real) %.2f | noise: 4v4 draws %.2f single %.2f' % (
                lead, model, len(names), row['err_real'], row['seed_split'], row['single_draw'])
            variants = ['sim', 'sim_head', 'sim_wrist_l', 'sim_wrist_r', 'px', 'px_head'] + (['other'] if lead == 49 else [])
            for v in variants:
                t = tips(v)
                shift = norm(t.mean(1) - real.mean(1))
                row[v] = dict(shift=float(shift.mean()), err=float(norm(t.mean(1) - truth).mean()), each=shift.tolist())
                text += '\n      %-12s shift %s | err %.2f' % (v, ci(shift), row[v]['err'])
            row['err_each'] = norm(real.mean(1) - truth).tolist()
            RESULT['m1/%d/%s' % (lead, model)] = row
            print(text)
    days = [META[n]['day'] for n in HELD]
    for model in MODELS:
        e = np.array(RESULT['m1/49/%s' % model]['err_each'])
        print('check %-4s err by day old %.2f new %.2f' % (model, e[[d == '2026-12-18' for d in days]].mean(),
                                                           e[[d == '2026-12-23' for d in days]].mean()))


def m3(preds):
    places = json.loads((HERE / 'places.json').read_text())
    real = places['real_train']
    n_in = len(places['inside'])
    xy = np.array(places['inside'] + places['outside'])
    print('\n== M3: follow = hand displacement / bottle displacement (1 = as the demos do)')
    maps = {}
    for day in places['days']:
        names = [n for n in real if META[n]['day'] == day]
        x = np.c_[[real[n] for n in names], np.ones(len(names))] * [100, 100, 1]
        y = np.stack([target(n, META[n]['grasp'])[:2] for n in names])
        maps[day] = np.linalg.lstsq(x, y, rcond=None)[0].T  # (2, 3): hand xy from bottle xy (cm)
        res = norm(y - x @ maps[day].T)
        print('demos %s n=%d map %s residual %.2f cm' % (day, len(names), np.round(maps[day][:, :2], 2).tolist(), res.mean()))

    def follow(pred, truth, fit):
        """Least-squares share of the demos' displacement that the prediction shows, about the centre `fit` points."""
        dp, dt = pred - pred[fit].mean(0), truth - truth[fit].mean(0)
        return dp, dt

    for cond in ('armstate', 'meanstate'):
        for model in MODELS:
            row = dict(inside=[], outside_from_inside=[], err_in=[], err_out=[], err_each=[])
            for day in places['days']:
                pred = np.stack([tip_cm('l', preds['%s|m3/%s/%d/%s' % (model, day, i, cond)][:, 49]).mean(0)[:2]
                                 for i in range(len(xy))])
                truth = np.c_[xy * 100, np.ones(len(xy))] @ maps[day].T
                dp, dt = follow(pred, truth, slice(0, n_in))
                row['inside'].append((dp[:n_in] * dt[:n_in]).sum() / (dt[:n_in] ** 2).sum())
                row['outside_from_inside'].append((dp[n_in:] * dt[n_in:]).sum() / (dt[n_in:] ** 2).sum())
                err = norm(pred - truth)
                row['err_in'].append(err[:n_in].mean())
                row['err_out'].append(err[n_in:].mean())
                row['err_each'].append(err.tolist())
            RESULT['m3/%s/%s' % (cond, model)] = {k: np.asarray(v).tolist() for k, v in row.items()}
            print('%-9s %-4s follow inside %.2f (days %s) outside %.2f (days %s) | err to demo map cm in %.2f out %.2f' % (
                cond, model, np.mean(row['inside']), np.round(row['inside'], 2), np.mean(row['outside_from_inside']),
                np.round(row['outside_from_inside'], 2), np.mean(row['err_in']), np.mean(row['err_out'])))
    print('outside places: distance to the nearest train bottle %.1f cm, inside %.1f cm' % (
        100 * np.mean(places['nearest_train_m'][n_in:]), 100 * np.mean(places['nearest_train_m'][:n_in])))
    # the same measure on the real held-out episodes (their own images and state, or the paired sim render)
    print('held-out episodes, lead 49: follow of the recorded hand (slope over 14 places)')
    truth = np.stack([target(n, META[n]['grasp'])[:2] for n in HELD])
    days = np.array([META[n]['day'] for n in HELD])
    for model in MODELS:
        out = []
        for variant in ('real', 'sim', 'px'):
            pred = np.stack([tip_cm('l', preds['%s|m1/%s/49/%s' % (model, n, variant)][:, 49]).mean(0)[:2] for n in HELD])
            dp, dt = pred.copy(), truth.copy()
            for d in set(days):  # remove each day's own offset
                dp[days == d] -= pred[days == d].mean(0)
                dt[days == d] -= truth[days == d].mean(0)
            out.append((variant, round(float((dp * dt).sum() / (dt ** 2).sum()), 2)))
            RESULT['held_follow/%s/%s' % (variant, model)] = out[-1][1]
        print(' ', model, out)


def ridge(x, y, query):
    """Linear ridge in dual form (as dissect/features.py); returns (prediction, leave-one-out score of the fit set)."""
    x_mean, y_mean, n = x.mean(0), y.mean(0), len(x)
    xc, yc = (x - x_mean).astype(np.float64), y - y_mean
    gram = xc @ xc.T
    scale = np.trace(gram) / n
    best = None
    for lam in (1e-4, 1e-3, 1e-2, 1e-1, 1.0, 10.0):
        inverse = np.linalg.inv(gram + lam * scale * np.eye(n))
        hat = gram @ inverse
        loo = (yc - hat @ yc) / np.clip(1 - np.diag(hat) - 1 / n, 1e-6, None)[:, None]
        score = float((loo ** 2).mean())
        if best is None or score < best[0]:
            best = (score, inverse @ yc)
    return y_mean + (query - x_mean) @ xc.T @ best[1], best[0]


def m2():
    F = np.load(HERE / 'feats.npz')

    def blob(name):
        img = E[name + '/0/head']
        r, g, b = (img[..., i].astype(int) for i in range(3))
        ys, xs = np.nonzero((g > r + 25) & (g > b + 5) & (g > 60))
        keep = (abs(xs - np.median(xs)) < 60) & (abs(ys - np.median(ys)) < 60)
        return [xs[keep].mean(), ys[keep].mean()]

    targets = dict(bottle_px=blob, hand_cm=lambda n: target(n, META[n]['grasp']))
    y = {k: {s: np.array([f(n) for n in names]) for s, names in (('train', TRAIN), ('held', HELD))} for k, f in targets.items()}
    print('\n== M2: ridge probe, fit %d train, test %d held; error of bottle (head px) and grasp-time hand (cm)' % (len(TRAIN), len(HELD)))
    for k in y:
        print('average of train: %s %.1f' % (k, norm(y[k]['held'] - y[k]['train'].mean(0)).mean()))

    def probe(label, x_of):
        for k in y:
            pred, loo = ridge(x_of(TRAIN), y[k]['train'], x_of(HELD))
            err = norm(pred - y[k]['held'])
            RESULT['m2/%s/%s' % (label, k)] = dict(err=float(err.mean()), loo=loo, each=err.tolist())

    def show(label):
        a, b = RESULT['m2/%s/bottle_px' % label], RESULT['m2/%s/hand_cm' % label]
        print('%-38s bottle %5.1f px | hand %s cm' % (label, a['err'], ci(b['each'])))

    for moment in ('first', 'g49'):
        for cams, pick in (('all', [0, 1, 2]), ('head', [0])):
            for stage in ('vision', 'connector'):
                label = '%s %s %s' % (moment, stage, cams)
                probe(label, lambda names: np.stack([F['all|%s/%s|%s' % (n, moment, stage)][pick].ravel() for n in names]).astype(np.float32))
                show(label)
            per = F['all|%s/%s|connector' % (TRAIN[0], moment)].shape[1]
            tokens = slice(0, per) if cams == 'head' else slice(None)
            label = '%s lm_out %s' % (moment, cams)
            probe(label, lambda names: np.stack([F['all|%s/%s|lm_out' % (n, moment)][tokens].ravel() for n in names]).astype(np.float32))
            show(label)
            layers = F['all|%s/%s|lm_v' % (TRAIN[0], moment)].shape[0]
            for layer in range(layers):
                probe('%s lm_v%d %s' % (moment, layer, cams),
                      lambda names: np.stack([F['all|%s/%s|lm_v' % (n, moment)][layer][tokens].ravel() for n in names]).astype(np.float32))
            for k in y:  # the layer is chosen on the fit set only
                best = min(range(layers), key=lambda l: RESULT['m2/%s lm_v%d %s/%s' % (moment, l, cams, k)]['loo'])
                RESULT['m2/%s lm_v_best %s/%s' % (moment, cams, k)] = dict(RESULT['m2/%s lm_v%d %s/%s' % (moment, best, cams, k)], layer=best)
            show('%s lm_v_best %s' % (moment, cams))
            print('   per-layer V, bottle px:', [round(RESULT['m2/%s lm_v%d %s/bottle_px' % (moment, l, cams)]['err']) for l in range(layers)])
        for model in MODELS:
            label = '%s expert %s' % (moment, model)
            probe(label, lambda names: np.stack([F['%s|%s/%s|expert' % (model, n, moment)][[0, 12, 24, 36, 49]].ravel()
                                                 for n in names]).astype(np.float32))
            show(label)
            if moment == 'g49':
                for split, names in (('train', TRAIN), ('held', HELD)):
                    out = np.stack([tip_cm('l', F['%s|%s/g49|chunk' % (model, n)][49]) for n in names])
                    err = norm(out - y['hand_cm'][split])
                    RESULT['m2/output/%s/%s' % (model, split)] = dict(err=float(err.mean()), each=err.tolist())
                    print('   the policy output itself (%s) hand %s cm' % (split, ci(err)))


preds = dict(np.load(HERE / 'preds_m13.npz'))
m1(preds)
m3(preds)
if (HERE / 'feats.npz').exists():
    m2()
(HERE / 'results.json').write_text(json.dumps(RESULT))
