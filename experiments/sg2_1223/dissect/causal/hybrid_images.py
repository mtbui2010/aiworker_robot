"""Real / sim hybrids of one moment. Parts: bottle, arm (with gripper), box, background (all the rest).

fix_P    the sim image with part P taken from the real image
break_P  the real image with part P taken from the sim image
seam_P   the real image with only a 3 px ring along P's mask border taken from the sim image (seam control)
colour_all       the sim image with per-channel mean and spread matched to the real one
A part's mask covers it in BOTH images (sim segmentation grown, plus what is found in the real one), edges feathered.
"""
import cv2
import numpy as np

from analyze_lib import E, HERE

PARTS = ('bottle', 'arm', 'box', 'background')
sim = np.load(HERE / 'sim.npz')
masks = np.load(HERE / 'masks.npz')


def grow(mask, size):
    return cv2.dilate(mask.astype(np.uint8), np.ones((size, size), np.uint8)).astype(bool)


def real_bottle(img):
    """The green bottle of the real frame with its cap: hull of the largest green component, stretched upwards."""
    mask = cv2.inRange(cv2.cvtColor(img, cv2.COLOR_RGB2HSV), (65, 110, 25), (100, 255, 255))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    out = np.zeros(mask.shape, np.uint8)
    if count < 2:
        return out.astype(bool)
    k = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    if stats[k, cv2.CC_STAT_AREA] < 400:
        return out.astype(bool)
    points = np.argwhere(labels == k)[:, ::-1].astype(np.int32)
    lift = np.array([0, int(0.45 * stats[k, cv2.CC_STAT_WIDTH])], np.int32)  # the cork cap stands above the sleeve
    hull = cv2.convexHull(np.concatenate([points, points - lift]))
    cv2.fillConvexPoly(out, hull, 1)
    return out.astype(bool)


def part_masks(name, lead, cam):
    """{part: mask}; the four cover the image, the bottle winning over the arm and the arm over the box."""
    key = '%s/%d/%s' % (name, lead, cam)
    real = E[key]
    bottle = grow(masks[key + '/bottle'] | real_bottle(real), 13)
    arm = grow(masks[key + '/arm'], 25)
    dark = cv2.cvtColor(real, cv2.COLOR_RGB2HSV)[..., 2] < 60  # the real arm and cables next to the sim arm
    arm |= dark & grow(masks[key + '/arm'], 81)
    arm &= ~bottle
    box = grow(masks[key + '/box'], 21) & ~bottle & ~arm
    return dict(bottle=bottle, arm=arm, box=box, background=~(bottle | arm | box))


def paste(base, other, mask):
    alpha = cv2.GaussianBlur(mask.astype(np.float32), (0, 0), 2.0)[..., None]
    return np.clip(base * (1 - alpha) + other * alpha + 0.5, 0, 255).astype(np.uint8)


def match_colour(source, target, regions):
    out = source.astype(np.float32).copy()
    for region in regions:
        if region.sum() < 200:
            continue
        a, b = source[region].astype(np.float32), target[region].astype(np.float32)
        out[region] = (a - a.mean(0)) * np.clip(b.std(0) / (a.std(0) + 1e-6), 0.5, 2.0) + b.mean(0)
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)


def variants(name, lead):
    """{variant: {camera: image}}."""
    out = {}
    for cam in ('head', 'wrist_l', 'wrist_r'):
        key = '%s/%d/%s' % (name, lead, cam)
        real, fake = E[key], sim['m1/' + key]
        parts = part_masks(name, lead, cam)
        row = dict(real=real, sim=fake)
        for part, mask in parts.items():
            row['fix_' + part] = paste(fake, real, mask)
            row['break_' + part] = paste(real, fake, mask)
            if part != 'box':
                ring = grow(mask, 3) & grow(~mask, 3)
                row['seam_' + part] = np.where(ring[..., None], fake, real)
        row['colour_all'] = match_colour(fake, real, [np.ones(real.shape[:2], bool)])
        for variant, img in row.items():
            out.setdefault(variant, {})[cam] = img
    return out


if __name__ == '__main__':
    show = ('real', 'sim', 'fix_bottle', 'fix_arm', 'fix_box', 'fix_background', 'colour_all')
    lines = []
    for name, lead in (('held0', 49), ('held2', 49), ('held9', 100)):
        v = variants(name, lead)
        for cam, size in (('head', (318, 180)), ('wrist_l', (180, 240))):
            line = np.hstack([cv2.resize(v[k][cam], size) for k in show])
            line = cv2.copyMakeBorder(line, 0, 4, 0, 318 * len(show) - line.shape[1], cv2.BORDER_CONSTANT)
            lines.append(line)
    cv2.imwrite(str(HERE / 'hybrid_look.jpg'), cv2.cvtColor(np.vstack(lines), cv2.COLOR_RGB2BGR))
