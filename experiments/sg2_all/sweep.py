"""Threshold sweep for the still definition: fraction of still frames, leading/trailing still and pauses at several arm thresholds.

usage: sweep.py       (reads v4 and v5 only; prints a table, also the rest noise of state and action separately)
"""
import numpy as np

import trim_plan as T
from measure import SOURCES


def main():
    for name, root in SOURCES.items():
        eps = T.load(root)
        s_rest = np.concatenate([T.window_motion(s)[:5, T.ARMS].max(1) for s, a in eps.values()])
        a_rest = np.concatenate([T.window_motion(a)[:5, T.ARMS].max(1) for s, a in eps.values()])
        g_s = np.concatenate([T.window_motion(s)[:5, list(T.GRIPPERS)].max(1) for s, a in eps.values()])
        g_a = np.concatenate([T.window_motion(a)[:5, list(T.GRIPPERS)].max(1) for s, a in eps.values()])
        print('== %s rest (first 5 frames) p50/p90: arm state %.4f/%.4f action %.4f/%.4f | gripper state %.3f/%.3f action %.3f/%.3f' % (
            name, *np.percentile(s_rest, (50, 90)), *np.percentile(a_rest, (50, 90)), *np.percentile(g_s, (50, 90)),
            *np.percentile(g_a, (50, 90))))
        for arm_thr in (0.01, 0.02, 0.03, 0.05):
            for grip_thr in (0.02, 0.05, 0.1):
                T.ARM_THR, T.GRIP_THR = arm_thr, grip_thr
                rows = [T.plan(s, a)[1] for s, a in eps.values()]
                n, kept = sum(r['n'] for r in rows), sum(r['kept'] for r in rows)
                pauses = [p for r in rows for p in r['pauses']]
                print('  arm %.2f grip %.2f: still %.1f %% | lead s med %.2f p90 %.2f | trail s med %.2f | pauses>1.5s %d (%.0f s) | cut %.1f %% | len med %.1f s' % (
                    arm_thr, grip_thr, 100 * np.mean([r['still'] for r in rows]), np.median([r['lead'] for r in rows]) / 15,
                    np.percentile([r['lead'] for r in rows], 90) / 15, np.median([r['trail'] for r in rows]) / 15, len(pauses),
                    sum(pauses) / 15, 100 * (1 - kept / n), np.median([r['kept'] for r in rows]) / 15))


if __name__ == '__main__':
    main()
