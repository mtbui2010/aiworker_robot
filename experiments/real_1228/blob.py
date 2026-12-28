"""The green bottle on the table in a head frame: centre x and bottom y of the largest green blob, in pixels."""
import numpy as np
from scipy import ndimage


def green_blob(img):
    """(cx, bottom_y, area) or None; img is an HxWx3 uint8 array."""
    r, g, b = (img[..., i].astype(int) for i in range(3))
    mask = (g > r + 25) & (g > b - 5) & (g > 50)
    labels, count = ndimage.label(ndimage.binary_opening(mask))
    if not count:
        return None
    sizes = ndimage.sum(mask, labels, range(1, count + 1))
    best = int(np.argmax(sizes)) + 1
    ys, xs = np.nonzero(labels == best)
    if len(xs) < 150:
        return None
    return float(xs.mean()), float(np.percentile(ys, 98)), int(len(xs))
