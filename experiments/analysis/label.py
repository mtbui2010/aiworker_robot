"""Find the bottle cork in a head frame and paint a white paper label under it (counterfactual 'label present')."""
import numpy as np
from scipy import ndimage

REGION = (0.05, 0.40, 0.55, 0.90)  # x0, y0, x1, y1 as fractions of the head frame: where the bottle stands


def find_cork(head):
    """(cx, cy, width) of the cork cap in the head frame, or None. The cork is the most saturated brown blob in the region."""
    h, w, _ = head.shape
    x0, y0, x1, y1 = int(REGION[0] * w), int(REGION[1] * h), int(REGION[2] * w), int(REGION[3] * h)
    crop = head[y0:y1, x0:x1].astype(int)
    r, g, b = crop[..., 0], crop[..., 1], crop[..., 2]
    mask = (r - b > 45) & (r > 90) & (r < 215) & (r > g) & (g > b)
    mask = ndimage.binary_opening(mask, iterations=1)
    labels, count = ndimage.label(mask)
    best = None
    for i in range(1, count + 1):
        ys, xs = np.nonzero(labels == i)
        if len(xs) < 40 or len(xs) > 2500:
            continue
        width = xs.max() - xs.min() + 1
        height = ys.max() - ys.min() + 1
        if not 0.6 < width / height < 2.0:
            continue
        score = len(xs)
        if best is None or score > best[0]:
            best = (score, x0 + xs.mean(), y0 + ys.mean(), width, height)
    return None if best is None else best[1:]


# cork centre (x, y) in the 848x480 head frame, read by eye on the first frame of each v4 run (the automatic search
# above also picks the amber liquid, so it is not used for the experiment)
MANUAL_CORK = {'073048': (327, 295), '073258': (316, 278), '073324': (295, 280), '073400': (303, 292),
               '073448': (295, 295), '073529': (283, 292), '073556': (295, 282)}
CORK_SIZE = (22, 20)  # width, height in pixels


def add_label(head, cork):
    """A copy of the head frame with a white wrap under the cork (about the size of the original label)."""
    cx, cy, width, height = cork
    out = head.copy()
    left = int(cx - 0.6 * width)
    right = int(cx + 0.6 * width)
    top = int(cy + 0.7 * height)
    bottom = int(top + 2.2 * width)
    patch = out[top:bottom, left:right].astype(float)
    white = np.array([235, 235, 232], dtype=float)
    out[top:bottom, left:right] = (0.15 * patch + 0.85 * white).astype(np.uint8)  # keeps a little of the shading below
    return out
