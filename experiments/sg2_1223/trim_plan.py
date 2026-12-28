"""Still-frame detection and the trim plan shared by measure.py and build_all.py (reads the datasets only).

A frame t is STILL when, over the window [t - HALF, t + HALF] (5 frames = 0.33 s at 15 fps), no arm joint of the state or the
action moves more than ARM_THR rad from its value at t and no gripper more than GRIP_THR (gripper units).
The plan for one episode keeps every moving frame and cuts only still frames:
  leading still run  -> its last LEAD_KEEP frames are kept (about 0.5 s before the first motion)
  trailing still run -> its first LEAD_KEEP frames are kept
  inner still run longer than PAUSE_MAX frames (1.5 s) -> PAUSE_KEEP frames (1 s) are kept, half at each end
Frames within PROTECT frames (1 s) of a gripper open/close event (state or action crossing the middle of its range) are never cut.
"""
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

FPS = 15
HALF = 2
ARM_THR = 0.015          # rad (0.86 deg): just above the p90 jitter of the resting leader arm (action), 0.013 rad
GRIP_THR = 0.05          # gripper units (range about 0-1): about the p90 jitter of the resting gripper state
LEAD_KEEP = 8            # 0.53 s
PAUSE_MAX = 23           # 1.53 s
PAUSE_KEEP = 15          # 1.0 s
PROTECT = 15             # 1.0 s
ARMS = [*range(7), *range(8, 15)]
GRIPPERS = (7, 15)


def load(root):
    """{episode: (state (n,16), action (n,16))} of a LeRobot v3 dataset, in frame order."""
    files = sorted((Path(root) / 'data').rglob('*.parquet'))
    out = {}
    for f in files:
        t = pq.read_table(f, columns=['episode_index', 'frame_index', 'observation.state', 'action'])
        ep, fr = t['episode_index'].to_numpy(), t['frame_index'].to_numpy()
        st = np.array(t['observation.state'].to_pylist(), dtype=np.float64)
        ac = np.array(t['action'].to_pylist(), dtype=np.float64)
        for e in np.unique(ep):
            sel = np.nonzero(ep == e)[0]
            sel = sel[np.argsort(fr[sel])]
            out[int(e)] = (st[sel], ac[sel])
    return out


def window_motion(x, half=HALF):
    """(n, d) largest |x[t+k] - x[t]| for |k| <= half (edges use the frames that exist)."""
    n = len(x)
    best = np.zeros_like(x)
    for k in range(-half, half + 1):
        idx = np.clip(np.arange(n) + k, 0, n - 1)
        best = np.maximum(best, np.abs(x[idx] - x))
    return best


def still_mask(state, action):
    """Boolean (n,) still frames (both state and action quiet on every joint and gripper)."""
    m = np.maximum(window_motion(state), window_motion(action))
    return (m[:, ARMS].max(1) < ARM_THR) & (m[:, list(GRIPPERS)].max(1) < GRIP_THR)


def gripper_events(state, action):
    """Sorted frames where a gripper (state or action) crosses the middle of its range in this episode."""
    events = set()
    for x in (state, action):
        for g in GRIPPERS:
            mid = (x[:, g].min() + x[:, g].max()) / 2
            if x[:, g].max() - x[:, g].min() < 0.1:
                continue            # this gripper does not move in the episode
            above = x[:, g] > mid
            events.update((np.nonzero(above[1:] != above[:-1])[0] + 1).tolist())
    return sorted(events)


def grasp_frame(state):
    """First rising crossing of the left gripper state past the middle of its range (as analysis/grasp_pose.py)."""
    g = state[:, 7]
    mid = (g.min() + g.max()) / 2
    rising = np.nonzero((g[:-1] <= mid) & (g[1:] > mid))[0]
    return int(rising[0]) + 1 if len(rising) else None


def runs(mask):
    """[(start, end_exclusive)] of the True runs."""
    edges = np.diff(np.r_[0, mask.astype(int), 0])
    return list(zip(np.nonzero(edges == 1)[0], np.nonzero(edges == -1)[0]))


def plan(state, action):
    """Keep mask (n,) and a summary dict for one episode."""
    n = len(state)
    still = still_mask(state, action)
    cut = np.zeros(n, bool)
    lead = trail = 0
    pauses = []
    for a, b in runs(still):
        if a == 0 and b == n:
            continue                        # never moves: leave it alone (reported by measure.py)
        if a == 0:
            lead = b
            cut[:max(0, b - LEAD_KEEP)] = True
        elif b == n:
            trail = b - a
            cut[a + LEAD_KEEP:] = True
        elif b - a > PAUSE_MAX:
            pauses.append(b - a)
            head = PAUSE_KEEP // 2
            cut[a + head:b - (PAUSE_KEEP - head)] = True
    events = gripper_events(state, action)
    for e in events:
        cut[max(0, e - PROTECT):e + PROTECT + 1] = False
    keep = ~cut
    return keep, dict(n=n, kept=int(keep.sum()), still=float(still.mean()), lead=lead, trail=trail, pauses=pauses,
                      events=events, grasp=grasp_frame(state), grasp_after=(None if grasp_frame(state) is None else
                                                                             int(keep[:grasp_frame(state)].sum())))
