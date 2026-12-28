"""Summary of match.json: bottle pixel offset and arm-outline distance, real frames against sim renders."""
import json
from pathlib import Path

import numpy as np

rows = json.loads((Path(__file__).parent / 'match.json').read_text())
print('box edge px: median %.1f' % np.median([r['box_edge_px'] for r in rows.values()]))
for lead in ('0', '100', '75', '49'):
    for cam in ('head', 'wrist_l', 'wrist_r'):
        off, seen, arm, shifted = [], [0, 0, 0], [], []
        for r in rows.values():
            c = r['leads'].get(lead, {}).get(cam)
            if c is None:
                continue
            a, b = c['bottle_real'], c['bottle_sim']
            seen[0] += a is not None
            seen[1] += b is not None
            seen[2] += 1
            if a and b:
                off.append(np.subtract(b, a))
            if 'arm_edge_px' in c:
                arm.append(c['arm_edge_px'])
                shifted.append(c['arm_edge_px_shift20'])
        off = np.array(off)
        if len(off):
            d = np.linalg.norm(off, axis=1)
            text = 'bottle offset median %.0f px max %.0f (mean dx %.0f dy %.0f)' % (np.median(d), d.max(), *off.mean(0))
        else:
            text = 'bottle offset n/a'
        print('lead %-3s %-7s n=%d bottle seen real %d sim %d | %s | arm outline to real edge %.1f px (shifted 20 px: %.1f)' % (
            lead, cam, seen[2], seen[0], seen[1], text, np.median(arm) if arm else -1, np.median(shifted) if shifted else -1))
