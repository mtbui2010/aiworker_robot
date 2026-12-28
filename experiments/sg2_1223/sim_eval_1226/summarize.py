"""Success with a Wilson 95 % interval, failure stages and paired differences per model and test."""
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, __import__('os').path.expandvars('$WORK_ROOT/aiworker_robot/sim/handover/eval'))
import report  # noqa: E402

HERE = Path(__file__).resolve().parent


def wilson(k, n, z=1.96):
    p, d = k / n, 1 + z * z / n
    centre, half = p + z * z / (2 * n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (centre - half) / d, (centre + half) / d


def sign_test(a, b):
    """Exact McNemar p value of two paired success lists."""
    up, down = sum(x and not y for x, y in zip(a, b)), sum(y and not x for x, y in zip(a, b))
    n = up + down
    return 1.0 if n == 0 else min(1.0, 2 * sum(math.comb(n, i) for i in range(min(up, down) + 1)) / 2 ** n)


for test in ('in', 'out'):
    loaded = report.load(HERE / ('results_' + test))
    wins = {model: {r['name']: r['success'] for r in rows} for (model, _), rows in loaded.items()}
    print('== test', test)
    for (model, _), rows in loaded.items():
        s = report.summary(rows)
        low, high = wilson(s['success'], s['n'])
        print('%-30s n=%d success %d [%.0f-%.0f %%] failed_at %s knocked %d ended %s' % (
            model, s['n'], s['success'], 100 * low, 100 * high, s['failed_at'], s['knocked_over'], s['ended']))
    names = list(wins)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            keys = sorted(set(wins[a]) & set(wins[b]))
            p = sign_test([wins[a][k] for k in keys], [wins[b][k] for k in keys])
            if p < 0.05:
                print('   paired p=%.4f: %s vs %s' % (p, a, b))
