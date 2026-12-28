"""Bottle offset sim - real with a hue-based detector (the old green threshold took only a patch of the darker sim bottle).

usage: measure.py SIM_NPZ...   (held-out frames at 100, 75 and 49 frames before the grasp; head 848 px, wrist 480 px wide)
Measured per frame: centre column (dx), top row of the sleeve (dy) and width ratio of the largest green component.
"""
import sys

import cv2
import numpy as np

from analyze_lib import E, HELD, HERE


def bottle(img):
    """(centre x, top y, width) of the largest green component, or None (too small or cut at a side)."""
    mask = cv2.inRange(cv2.cvtColor(img, cv2.COLOR_RGB2HSV), (65, 110, 25), (100, 255, 255))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    if count < 2:
        return None
    k = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    x, y, w, h, area = stats[k]
    if area < 400 or x <= 1 or x + w >= img.shape[1] - 1 or y <= 1:
        return None
    ys, xs = np.nonzero(labels == k)
    left, right = np.percentile(xs, 1), np.percentile(xs, 99)
    return np.array([(left + right) / 2, np.percentile(ys, 1), right - left])


for file in sys.argv[1:]:
    sim = np.load(HERE / file)
    print(file)
    for cam in ('head', 'wrist_l'):
        for lead in (100, 75, 49):
            rows = []
            for name in HELD:
                key = 'm1/%s/%d/%s' % (name, lead, cam)
                if key not in sim:
                    continue
                a, b = bottle(E['%s/%d/%s' % (name, lead, cam)]), bottle(sim[key])
                if a is not None and b is not None:
                    rows.append((b[0] - a[0], b[1] - a[1], b[2] / a[2]))
            r = np.array(rows)
            if len(r):
                print('  %-7s lead %-3d n=%2d offset median %.0f px (mean dx %+.0f dy %+.0f) width sim/real %.2f' % (
                    cam, lead, len(r), np.median(np.hypot(r[:, 0], r[:, 1])), r[:, 0].mean(), r[:, 1].mean(), np.median(r[:, 2])))
