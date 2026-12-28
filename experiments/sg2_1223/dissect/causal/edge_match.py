"""Bottle offset sim - real without any colour: the sim bottle's edge picture is searched in the real edge picture.

usage: edge_match.py SIM_NPZ   held-out frames; offset = where the sim bottle is minus where the real one is; scale =
real size / sim size. Writes edge_check.jpg (the found box on the real frame beside the sim box).
"""
import sys

import cv2
import numpy as np

from analyze_lib import E, HELD, HERE
from measure_np import bottle


def edges(img):
    grey = cv2.GaussianBlur(cv2.cvtColor(img, cv2.COLOR_RGB2GRAY), (0, 0), 1.5).astype(np.float32)
    return np.hypot(cv2.Sobel(grey, cv2.CV_32F, 1, 0), cv2.Sobel(grey, cv2.CV_32F, 0, 1))


def match(real, fake, found):
    """(dx, dy, scale, score): the template is the cap and upper sleeve of the sim bottle."""
    x, top, width = found
    half = 0.75 * width
    x0, x1 = int(max(0, x - half)), int(min(fake.shape[1], x + half))
    y0, y1 = int(max(0, top - 0.6 * width)), int(min(fake.shape[0], top + 1.2 * width))
    template = edges(fake)[y0:y1, x0:x1]
    target = edges(real)
    best = None
    for scale in np.arange(0.8, 1.31, 0.05):
        scaled = cv2.resize(template, None, fx=scale, fy=scale)
        pad = 90
        sx0, sy0 = max(0, x0 - pad), max(0, y0 - pad)
        window = target[sy0:y1 + pad, sx0:x1 + pad]
        if scaled.shape[0] >= window.shape[0] or scaled.shape[1] >= window.shape[1]:
            continue
        result = cv2.matchTemplate(window, scaled, cv2.TM_CCOEFF_NORMED)
        _, score, _, where = cv2.minMaxLoc(result)
        if best is None or score > best[0]:
            centre_real = np.array([sx0 + where[0], sy0 + where[1]]) + np.array(scaled.shape[::-1]) / 2
            centre_fake = np.array([(x0 + x1) / 2, (y0 + y1) / 2])
            best = (score, *(centre_fake - centre_real), scale, (sx0 + where[0], sy0 + where[1], *scaled.shape[::-1]),
                    (x0, y0, x1 - x0, y1 - y0))
    return best


sim = np.load(HERE / sys.argv[1])
tiles = []
for cam in ('head', 'wrist_l'):
    for lead in (100, 75, 49):
        rows = []
        for name in HELD:
            key = 'm1/%s/%d/%s' % (name, lead, cam)
            if key not in sim:
                continue
            real, fake = E['%s/%d/%s' % (name, lead, cam)], sim[key]
            found = bottle(fake)
            if found is None:
                continue
            score, dx, dy, scale, at_real, at_fake = match(real, fake, found)
            if score < 0.35:
                continue
            rows.append((dx, dy, scale, score))
            if lead == 49:
                pair = []
                for img, (x, y, w, h) in ((real, at_real), (fake, at_fake)):
                    img = img.copy()
                    cv2.rectangle(img, (int(x), int(y)), (int(x + w), int(y + h)), (255, 255, 0), 2)
                    pair.append(cv2.resize(img, (424, 240) if cam == 'head' else (270, 360)))
                tiles.append(np.hstack(pair))
        r = np.array(rows)
        if len(r):
            print('%-7s lead %-3d n=%2d offset median %.0f px (mean dx %+.0f dy %+.0f) scale real/sim %.2f score %.2f' % (
                cam, lead, len(r), np.median(np.hypot(r[:, 0], r[:, 1])), r[:, 0].mean(), r[:, 1].mean(), np.median(r[:, 2]),
                np.median(r[:, 3])))
    if tiles:
        cv2.imwrite(str(HERE / ('edge_check_%s.jpg' % cam)), cv2.cvtColor(np.vstack(tiles[:7]), cv2.COLOR_RGB2BGR))
    tiles = []
