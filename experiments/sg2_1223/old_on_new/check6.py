"""Per-episode cm on the 6 held-out episodes: this CPU run against the stored GPU eval (../eval)."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
for seed in (1000, 1001):
    gpu = json.loads((HERE.parent / f'eval/smolvla-v5__{seed}__3000.json').read_text())['groups']['new']
    cpu = json.loads((HERE / f'smolvla-v5-s{seed}.json').read_text())['asks']
    for ask in ('g49', 'g100'):
        rows = gpu[ask]['per_episode']
        print(seed, ask, 'n=%d' % len(rows), ' '.join('h%s %.1f/%.1f' % (e, rows[e]['cm'], cpu[ask].get('h' + e, float('nan')))
                                                  for e in rows), '| cpu keys', [k for k in cpu[ask] if k[0] == 'h'])
