"""Measure still frames, pauses, episode length and grasp time of v4 and v5 before and after the trim (reads only).

usage: measure.py [OUT_JSON]      thresholds and the plan: trim_plan.py
"""
import json
import sys

import numpy as np

import trim_plan as T

SOURCES = {'v4': __import__('os').path.expandvars('$FT_ROOT/data_v4/lerobot/sg2_bin_v4'),
           'v5': __import__('os').path.expandvars('$FT_ROOT/data_v5/lerobot/sg2_bin_v5_green')}


def pct(values, qs=(10, 50, 90)):
    v = np.asarray([x for x in values if x is not None], float)
    return ' / '.join('%.1f' % np.percentile(v, q) for q in qs) if len(v) else '-'


def noise_report(eps):
    """Window motion of the arms in the first 5 frames (robot at rest at home) against all frames: justifies ARM_THR."""
    rest, every, grip_rest = [], [], []
    for state, action in eps.values():
        m = np.maximum(T.window_motion(state), T.window_motion(action))
        rest.append(m[:5, T.ARMS].max(1))
        grip_rest.append(m[:5, list(T.GRIPPERS)].max(1))
        every.append(m[:, T.ARMS].max(1))
    rest, every, grip_rest = map(np.concatenate, (rest, every, grip_rest))
    q = (50, 90, 99)
    return ('arm window motion rad: first 5 frames p50/p90/p99 %s | all frames p10/p25/p50 %s | gripper at rest p50/p90/p99 %s' % (
        ' / '.join('%.4f' % np.percentile(rest, x) for x in q), ' / '.join('%.4f' % np.percentile(every, x) for x in (10, 25, 50)),
        ' / '.join('%.4f' % np.percentile(grip_rest, x) for x in q)))


def main(out_json=None):
    result = {}
    for name, root in SOURCES.items():
        eps = T.load(root)
        rows = {e: T.plan(s, a)[1] for e, (s, a) in eps.items()}
        f = T.FPS
        never = [e for e, r in rows.items() if r['still'] == 1.0]
        no_grasp = [e for e, r in rows.items() if r['grasp'] is None]
        n_before = sum(r['n'] for r in rows.values())
        n_after = sum(r['kept'] for r in rows.values())
        pauses = [p for r in rows.values() for p in r['pauses']]
        print('== %s: %d episodes, %d frames -> %d kept (%.1f %% cut)' % (name, len(rows), n_before, n_after, 100 * (1 - n_after / n_before)))
        print('  ' + noise_report(eps))
        print('  still fraction p10/p50/p90 %s %% | mean %.1f %%' % (pct([100 * r['still'] for r in rows.values()]),
                                                                    100 * np.mean([r['still'] for r in rows.values()])))
        print('  leading still s p10/p50/p90 %s | trailing still s %s' % (pct([r['lead'] / f for r in rows.values()]),
                                                                          pct([r['trail'] / f for r in rows.values()])))
        print('  inner pauses > %.1f s: %d in %d episodes, length s p50/p90/max %s, total %.0f s' % (
            T.PAUSE_MAX / f, len(pauses), sum(1 for r in rows.values() if r['pauses']), pct([p / f for p in pauses], (50, 90, 100)),
            sum(pauses) / f))
        print('  length s p10/p50/p90 before %s after %s' % (pct([r['n'] / f for r in rows.values()]),
                                                            pct([r['kept'] / f for r in rows.values()])))
        print('  left grasp time s p10/p50/p90 before %s after %s | no grasp found: %s | never moves: %s' % (
            pct([r['grasp'] / f for r in rows.values() if r['grasp'] is not None]),
            pct([r['grasp_after'] / f for r in rows.values() if r['grasp'] is not None]), no_grasp, never))
        result[name] = {str(e): r for e, r in rows.items()}
    if out_json:
        with open(out_json, 'w') as fh:
            json.dump(result, fh, indent=1, default=int)


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else None)
