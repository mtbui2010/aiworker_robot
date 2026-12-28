"""Does the policy follow the bottle? Move the bottle in the head frame (cut and paste) and see where the left arm goes."""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, __import__('os').path.expandvars('$FT_ROOT/analysis'))
import label  # noqa: E402
import probe_lib as P  # noqa: E402

OUT = Path(__import__('os').path.expandvars('$FT_ROOT/analysis/out'))
SEEDS = list(range(8))
BOTTLE_HALF_W, BOTTLE_TOP, BOTTLE_BOTTOM = 18, 16, 92  # bottle box around the cork centre in the 848x480 head frame
SHIFTS = [(0, 0), (-80, 0), (-40, 0), (40, 0), (80, 0), (0, -40), (0, 40), (-40, 40), (40, -40)]  # (dx, dy) in pixels
LEFT_ARM = list(range(7))
RIGHT_ARM = list(range(8, 15))
client = P.make_client()


def move_bottle(head, cork_xy, dx, dy):
    """A copy of the head frame with the bottle box moved by (dx, dy); the hole is filled from the table 60 px to its left."""
    cx, cy = cork_xy
    x0, x1, y0, y1 = cx - BOTTLE_HALF_W, cx + BOTTLE_HALF_W, cy - BOTTLE_TOP, cy + BOTTLE_BOTTOM
    out = head.copy()
    piece = head[y0:y1, x0:x1].copy()
    if (dx, dy) != (0, 0):
        out[y0:y1, x0:x1] = head[y0:y1, x0 - 60 - 2 * BOTTLE_HALF_W:x1 - 60 - 2 * BOTTLE_HALF_W]
    out[y0 + dy:y1 + dy, x0 + dx:x1 + dx] = piece
    return out


def chunks(frames, state):
    return [P.ask(client, frames, state, seed=s) for s in SEEDS]


results = {}
check_tiles = []
runs = sorted(d.name for d in P.RUNS.glob('20261218_*_real') if d.name[9:15] >= '073048')
for run in runs:
    key = run[9:15]
    df, _ = P.load_run(run)
    frames, state = P.frames_of(run, 0), P.state_of(df, 0)
    cork = label.MANUAL_CORK[key]
    base = chunks(frames, state)
    results[key] = {}
    for dx, dy in SHIFTS:
        edited = dict(frames, head=move_bottle(frames['head'], cork, dx, dy))
        other = chunks(edited, state)
        whole_left = float(np.mean([np.abs(a[:, LEFT_ARM] - b[:, LEFT_ARM]).mean() for a, b in zip(base, other)]))
        end_left = float(np.mean([np.abs(a[-1, LEFT_ARM] - b[-1, LEFT_ARM]).mean() for a, b in zip(base, other)]))
        whole_right = float(np.mean([np.abs(a[:, RIGHT_ARM] - b[:, RIGHT_ARM]).mean() for a, b in zip(base, other)]))
        results[key]['%d,%d' % (dx, dy)] = [round(whole_left, 4), round(end_left, 4), round(whole_right, 4)]
        if key in ('073400', '073448') and (dx, dy) in ((0, 0), (-80, 0), (80, 0), (0, 40)):
            h, w, _ = edited['head'].shape
            crop = Image.fromarray(edited['head'][int(h * .35):int(h * .95), int(w * .0):int(w * .6)]).resize((300, 300))
            check_tiles.append(crop)
    print(key, results[key], flush=True)
(OUT / 'shift_results.json').write_text(json.dumps(results, indent=1))
sheet = Image.new('RGB', (300 * 4, 300 * ((len(check_tiles) + 3) // 4)))
for i, t in enumerate(check_tiles):
    sheet.paste(t, (300 * (i % 4), 300 * (i // 4)))
sheet.save('/tmp/claude-1000/s/358533931124/scratchpad/shift_check.jpg', quality=88)
print('done')
