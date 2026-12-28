"""Overlay the left-gripper effect of the wrist_l occlusion grids on the wrist images, at the reach frames."""
from pathlib import Path

import numpy as np
from PIL import Image

OUT = Path(__import__('os').path.expandvars('$FT_ROOT/analysis/out'))
PATCH = 80
tiles = []
for key in ('073400_reach_wrist_l', '073448_reach_wrist_l', '073400_start_wrist_l', '073448_start_wrist_l'):
    grid = np.load(OUT / ('wgrid_%s.npy' % key))[..., 1]  # left gripper effect
    img = np.asarray(Image.open(OUT / ('wimg_%s.png' % key)).convert('RGB')).astype(float)
    h, w, _ = img.shape
    norm = np.clip(np.kron(grid, np.ones((PATCH, PATCH)))[:h, :w] / max(grid.max(), 1e-9), 0, 1)[..., None]
    over = (img * (1 - 0.65 * norm) + np.array([255, 0, 0]) * 0.65 * norm).astype(np.uint8)
    tiles.append(Image.fromarray(over).resize((240, 320)))
    top = np.dstack(np.unravel_index(np.argsort(grid, axis=None)[::-1][:3], grid.shape))[0]
    print(key, 'top cells (x, y, left-gripper delta):', [(int(c * PATCH + 40), int(r * PATCH + 40), round(float(grid[r, c]), 3)) for r, c in top])
sheet = Image.new('RGB', (240 * len(tiles), 320))
for i, t in enumerate(tiles):
    sheet.paste(t, (240 * i, 0))
sheet.save('/tmp/claude-1000/s/358533931124/scratchpad/wgrids.jpg', quality=88)
