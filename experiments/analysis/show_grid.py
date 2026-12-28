"""Overlay the occlusion grids on their head frames and list the strongest cells."""
from pathlib import Path

import numpy as np
from PIL import Image

OUT = Path(__import__('os').path.expandvars('$FT_ROOT/analysis/out'))
PATCH = 64
tiles = []
for npy in sorted(OUT.glob('grid_*.npy')):
    key = npy.stem[5:]
    grid = np.load(npy)
    head = np.asarray(Image.open(OUT / ('head_%s.png' % key)).convert('RGB')).astype(float)
    h, w, _ = head.shape
    heat = np.kron(grid, np.ones((PATCH, PATCH)))[:h, :w]
    norm = np.clip(heat / max(grid.max(), 1e-9), 0, 1)[..., None]
    red = np.array([255, 0, 0], dtype=float)
    over = (head * (1 - 0.6 * norm) + red * 0.6 * norm).astype(np.uint8)
    tile = Image.fromarray(over).resize((424, 240))
    tiles.append(tile)
    top = np.dstack(np.unravel_index(np.argsort(grid, axis=None)[::-1][:4], grid.shape))[0]
    print(key, 'median %.4f max %.4f' % (np.median(grid), grid.max()),
          'top cells (x px, y px, delta):', [(int(c * PATCH + 32), int(r * PATCH + 32), round(float(grid[r, c]), 4)) for r, c in top])
sheet = Image.new('RGB', (424 * 2, 240 * 2))
for i, t in enumerate(tiles):
    sheet.paste(t, (424 * (i % 2), 240 * (i // 2)))
sheet.save('/tmp/claude-1000/s/358533931124/scratchpad/grids.jpg', quality=88)
print([npy.stem for npy in sorted(OUT.glob('grid_*.npy'))])
