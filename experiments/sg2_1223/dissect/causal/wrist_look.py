"""Full-size left-wrist frames, real beside sim with the pixels the bottle detector takes marked red."""
import numpy as np
from PIL import Image, ImageDraw

from analyze_lib import E, HERE

sim = np.load(HERE / 'sim.npz')


def marked(img):
    r, g, b = (img[..., i].astype(int) for i in range(3))
    mask = (g > r + 25) & (g > b + 5) & (g > 60)
    ys, xs = np.nonzero(mask)
    out = img.copy()
    if len(xs):
        keep = (abs(xs - np.median(xs)) < 60) & (abs(ys - np.median(ys)) < 60)
        out[ys[keep], xs[keep]] = (255, 0, 0)
        out[ys[~keep], xs[~keep]] = (255, 0, 255)
    return out


rows = []
for name in ('held0', 'held5'):
    for lead in (100, 49):
        real = E['%s/%d/wrist_l' % (name, lead)]
        fake = sim['m1/%s/%d/wrist_l' % (name, lead)]
        line = Image.fromarray(np.hstack([real, fake, ((real.astype(int) + fake) // 2).astype(np.uint8), marked(real), marked(fake)]))
        ImageDraw.Draw(line).text((5, 5), '%s lead %d' % (name, lead), fill=(255, 255, 0))
        rows.append(np.array(line))
Image.fromarray(np.vstack(rows)).save(HERE / 'wrist_look.jpg')
