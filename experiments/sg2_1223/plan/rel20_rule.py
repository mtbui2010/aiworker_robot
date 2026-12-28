"""State hiding of the phase-mix strip run, by a rule fixed on 2026-12-28 before the rel20 results existed.

usage: rel20_rule.py     prints 0.2 or 0.5 (the numbers go to stderr); fails if a score is missing
0.2 if rel20-real beats rel-real (seed 1001) by more than 1 cm on the old-day g49 AND rel20-strip is not worse than
strip-rel (seed 1001) by more than 1 cm on the strip g49; otherwise 0.5.
"""
import json
import sys
from pathlib import Path

EVAL = Path(__file__).resolve().parent.parent / 'eval'
MARGIN_CM = 1.0


def g49(row, group):
    return json.loads((EVAL / ('%s__1001__8000.json' % row)).read_text())['groups'][group]['g49']['cm']


old, old20 = g49('rel-real', 'old'), g49('rel20-real', 'old')
strip, strip20 = g49('strip-rel', 'strip'), g49('rel20-strip', 'strip')
use = 0.2 if old - old20 > MARGIN_CM and strip20 - strip <= MARGIN_CM else 0.5
print('old g49: rel-real %.2f, rel20-real %.2f | strip g49: strip-rel %.2f, rel20-strip %.2f -> hide %.1f'
      % (old, old20, strip, strip20, use), file=sys.stderr)
print(use)
