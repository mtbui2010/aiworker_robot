"""Look at the cork detection and the painted label on the first head frame of each v4 run."""
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, __import__('os').path.expandvars('$FT_ROOT/analysis'))
import label  # noqa: E402
import probe_lib as P  # noqa: E402

runs = sorted(d.name for d in P.RUNS.glob('20261218_*_real') if d.name[9:15] >= '073048')
tiles = []
for run in runs:
    head = P.frames_of(run, 0)['head']
    cork = (*label.MANUAL_CORK[run[9:15]], *label.CORK_SIZE)
    for variant in ('orig', 'label'):
        frame = head if variant == 'orig' or cork is None else label.add_label(head, cork)
        h, w, _ = frame.shape
        crop = Image.fromarray(frame[int(h * 0.4):int(h * 0.9), int(w * 0.05):int(w * 0.55)]).resize((260, 260))
        ImageDraw.Draw(crop).text((4, 4), '%s %s' % (run[9:15], variant), fill='yellow')
        tiles.append(crop)
sheet = Image.new('RGB', (260 * 4, 260 * ((len(tiles) + 3) // 4)))
for i, t in enumerate(tiles):
    sheet.paste(t, (260 * (i % 4), 260 * (i // 4)))
sheet.save('/tmp/claude-1000/s/358533931124/scratchpad/label_check.jpg', quality=88)
