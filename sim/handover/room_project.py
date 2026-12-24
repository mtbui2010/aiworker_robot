"""Project calibrated views onto a flat surface of the room and combine them into one picture. Pure geometry.

A surface is a rectangle: corners TL, TR, BR, BL as seen from its visible side. Each texel takes the views that see it
from the front, inside the frame and outside the view's mask; `combine` keeps the sharpest of them, but drops samples
far from the per-texel median (a chair edge, a hand, a bottle that stood in front in that frame only).
"""
import cv2
import numpy as np

MIN_INCIDENCE = 0.15  # sine of the smallest angle between a viewing ray and the surface that still counts


def texel_points(corners, width, height):
    """World points (height, width, 3) of the texel centres."""
    tl, tr, _, bl = np.array(corners, float)
    u, v = (np.arange(width) + 0.5) / width, (np.arange(height) + 0.5) / height
    return tl + u[None, :, None] * (tr - tl) + v[:, None, None] * (bl - tl)


def normal_of(corners):
    """Unit normal pointing to the visible side."""
    tl, tr, _, bl = np.array(corners, float)
    normal = np.cross(bl - tl, tr - tl)
    return normal / np.linalg.norm(normal)


def sample_view(view, image, allowed, points, normal, min_incidence=MIN_INCIDENCE):
    """(colours (h, w, 3) float32, valid (h, w), quality (h, w)): what one view shows of the texels."""
    pixels, depth = view.project(points)
    width, height = view.size
    u, v = pixels[..., 0], pixels[..., 1]
    valid = (depth > 0.05) & (u >= 1) & (v >= 1) & (u <= width - 2) & (v <= height - 2)
    ray = view.pos - points
    distance = np.linalg.norm(ray, axis=-1)
    incidence = (ray @ normal) / np.maximum(distance, 1e-6)
    valid &= incidence > min_incidence
    ui, vi = np.clip(np.rint(u), 0, width - 1).astype(int), np.clip(np.rint(v), 0, height - 1).astype(int)
    valid &= allowed[vi, ui]
    colours = cv2.remap(image, u.astype(np.float32), v.astype(np.float32), cv2.INTER_LINEAR)
    # pixels per metre of the surface: near, frontal views first; the picture's rim is softer
    rim = np.minimum(np.minimum(u, width - 1 - u), np.minimum(v, height - 1 - v))
    quality = view.focal / np.maximum(distance, 0.05) * np.clip(incidence, 0, 1) * np.clip(rim / 24, 0.2, 1)
    return colours.astype(np.float32), valid, np.where(valid, quality, 0).astype(np.float32)


def combine(samples, top=5, reject=28.0, balance=True):
    """One picture of many (colours, valid, quality): (picture, seen). Keeps per texel the `top` best views,
    drops those more than `reject` grey levels from their median and blends the rest by quality squared.

    With `balance`, each view is first brought to the exposure of the others (the cameras' own auto exposure differs
    from demo to demo, which would show as blocks where the chosen views change)."""
    if not samples:
        raise ValueError("no view to combine")
    if balance and len(samples) > 1:
        first, seen = combine(samples, top, reject, False)
        samples = [_matched(sample, first, seen) for sample in samples]
    shape = samples[0][1].shape
    best_q = np.zeros((top, *shape), np.float32)
    best_c = np.zeros((top, *shape, 3), np.float32)
    for colours, _, quality in samples:
        worst = best_q.argmin(0)
        better = quality > np.take_along_axis(best_q, worst[None], 0)[0]
        rows, cols = np.nonzero(better)
        best_q[worst[rows, cols], rows, cols] = quality[rows, cols]
        best_c[worst[rows, cols], rows, cols] = colours[rows, cols]
    used = best_q > 0
    ordered = np.sort(np.where(used[..., None], best_c, np.nan).reshape(top, -1, 3), axis=0)  # nans go last
    count = used.reshape(top, -1).sum(0)
    middle = np.maximum(count - 1, 0)
    pick = np.arange(ordered.shape[1])
    median = (ordered[middle // 2, pick] + ordered[(middle + 1) // 2 * (count > 0), pick]) / 2
    median = np.nan_to_num(median).reshape(*shape, 3).astype(np.float32)
    near = np.abs(best_c - median).mean(-1) <= reject
    weight = np.where(used & near, best_q**2, 0)
    total = weight.sum(0)
    picture = (best_c * weight[..., None]).sum(0) / np.maximum(total, 1e-9)[..., None]
    seen = used.any(0)
    return np.where(total[..., None] > 0, picture, median), seen


def _matched(sample, reference, seen):
    """A view's colours scaled, per channel, to agree with the reference where both show the same texels."""
    colours, valid, quality = sample
    both = valid & seen
    if both.sum() < 100:
        return sample
    ratio = np.median(reference[both] / np.maximum(colours[both], 8.0), axis=0)
    return colours * np.clip(ratio, 0.7, 1.4).astype(np.float32), valid, quality


def fill_unseen(picture, seen, tone=None):
    """Smoothly continue a picture into the texels no view shows."""
    if seen.all():
        return picture
    height, width = seen.shape
    base = np.median(picture[seen], axis=0) if tone is None and seen.any() else (tone if tone is not None else 180)
    out = np.where(seen[..., None], picture, np.float32(base)).astype(np.float32)
    # push-pull: each coarser level fills the holes of the finer one from the colours around them
    weight = seen.astype(np.float32)
    colour = picture.astype(np.float32) * weight[..., None]
    levels = [(colour, weight)]
    while min(levels[-1][1].shape) > 4:
        c, w = levels[-1]
        size = (max(w.shape[1] // 2, 1), max(w.shape[0] // 2, 1))
        levels.append((cv2.resize(c, size, interpolation=cv2.INTER_AREA), cv2.resize(w, size, interpolation=cv2.INTER_AREA)))
    filled = np.full((*levels[-1][1].shape, 3), base, np.float32)
    for c, w in reversed(levels):
        up = cv2.resize(filled, (w.shape[1], w.shape[0]), interpolation=cv2.INTER_LINEAR)
        alpha = np.clip(w * 4, 0, 1)[..., None]
        filled = c / np.maximum(w, 1e-6)[..., None] * alpha + up * (1 - alpha)
    soft = cv2.GaussianBlur(seen.astype(np.float32), (0, 0), 4) * seen
    soft = np.clip(soft * 2 - 1, 0, 1)[..., None]
    out = out * soft + filled.reshape(height, width, 3) * (1 - soft)
    return out


def inside_quads(points, quads):
    """True for texels whose (x, y) lies in one of the convex outlines [(x, y), ...]."""
    out = np.zeros(points.shape[:2], bool)
    flat = points[..., :2].reshape(-1, 2).astype(np.float32)
    for quad in quads:
        poly = np.array(quad, np.float32)
        edges = np.roll(poly, -1, 0) - poly
        cross = edges[None, :, 0] * (flat[:, None, 1] - poly[None, :, 1]) - edges[None, :, 1] * (flat[:, None, 0] - poly[None, :, 0])
        out |= ((cross >= 0).all(1) | (cross <= 0).all(1)).reshape(out.shape)
    return out
