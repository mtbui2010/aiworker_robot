"""The bottle detector of measure.py alone."""
import cv2
import numpy as np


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
