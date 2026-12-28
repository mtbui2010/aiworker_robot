"""The rules of `make bin-data-clean`: what to cut out of a raw bin episode, and why. Pure numpy; files are tools/bin_data_clean.py.

A cut is a time interval removed from every stream and camera alike, later time stamps closed up. Cuts are only made where the
joints on both sides are close (no jump); paths of the state are never rewritten, so every image stays true.
The task: the left arm grasps the bottle, hands it to the right arm, the right arm drops it in a box.
"""
from dataclasses import dataclass, fields

import numpy as np

LEFT = slice(0, 7)  # the left arm joints in the 16-D state
ARMS = list(range(7)) + list(range(8, 15))
LEFT_GRIP, RIGHT_GRIP = 7, 15
CLOSED = {LEFT_GRIP: 0.5338, RIGHT_GRIP: 0.5515}  # rad, the thresholds of skills/_vla_phase.py
HELD_S = 0.5  # a gripper closed this long is a grasp, a shorter spike is not
JOIN_GRIP_RAD, JOIN_LIFT_M = 0.1, 0.01  # how much the grippers and the lift may differ across a cut
ACTION_GRIP_STILL = 0.05  # rad: a commanded gripper change above this is not a pause
LIFTED_CM, NEAR_GRASP_CM = 20.0, 10.0  # after being this far above the grasp, coming back below the second is a dip
SMOOTH_SIGMA_S = 0.07  # about one camera frame


@dataclass
class Rules:
    """Every threshold; 0 switches a rule off (speed: 1). The defaults are from the recorded sets (docs/vla_bin.md)."""

    idle_s: float = 1.0  # a pause at least this long is shortened
    idle_rad: float = 0.02  # range of every joint inside a pause
    idle_keep_s: float = 0.5  # what stays of a pause
    loop_s: float = 1.0  # shortest dithering that is cut before the grasp
    loop_rad: float = 0.05  # "back at the same pose"
    dip_cm: float = 5.0  # the left hand goes down this far and up again while it holds the bottle
    right_low_cm: float = 5.0  # the right hand this far below the left grasp height, before the grasp
    smooth_cm: float = 1.0  # cap of the change of an action at the hand
    speed: float = 1.0  # free motion this much faster
    join_rad: float = 0.06  # arm joints across a cut

    @classmethod
    def names(cls):
        return [f.name for f in fields(cls)]


@dataclass
class Episode:
    """The numbers the rules read, all on the time stamps of the state (seconds from the episode start)."""

    t: np.ndarray
    state: np.ndarray  # N x 16
    action: np.ndarray  # N x 16, the command in force
    lift: np.ndarray  # N
    left: np.ndarray  # N x 3, left hand, m
    right: np.ndarray


@dataclass
class Cut:
    rule: str
    start: float  # seconds from the episode start; samples with start <= t < end are removed
    end: float


@dataclass
class Plan:
    cuts: list
    refused: list  # (Cut, why)
    flags: list
    drop: str = ''  # why the whole episode is left out
    drop_rule: str = ''


def first_grasp(ep, gripper, after=0.0):
    """Index of the first closing of `gripper` held for HELD_S at or after `after` seconds, else None."""
    closed = ep.state[:, gripper] > CLOSED[gripper]
    start = None
    for i in np.flatnonzero(ep.t >= after):
        if not closed[i]:
            start = None
            continue
        start = i if start is None else start
        if ep.t[i] - ep.t[start] >= HELD_S:
            return int(start)
    return None


def idle_cuts(ep, rules):
    """Pauses where neither arm nor gripper moves, shortened to idle_keep_s (half on each side; the ends keep one half)."""
    if not rules.idle_s:
        return []
    limits = np.full(32, rules.idle_rad)  # 16 state columns, then 16 action columns
    limits[[LEFT_GRIP, RIGHT_GRIP]] = 2 * rules.idle_rad
    limits[16:] = 3 * rules.idle_rad  # the command of a teleop is noisier than the follower
    limits[[16 + LEFT_GRIP, 16 + RIGHT_GRIP]] = ACTION_GRIP_STILL
    values = np.concatenate([ep.state, ep.action], 1)
    cuts, i, n, half = [], 0, len(ep.t), rules.idle_keep_s / 2
    while i < n - 1:
        low, high, j = values[i].copy(), values[i].copy(), i + 1
        while j < n:
            low, high = np.minimum(low, values[j]), np.maximum(high, values[j])
            if np.any(high - low >= limits):
                break
            j += 1
        if ep.t[j - 1] - ep.t[i] < rules.idle_s:
            i += 1
            continue
        start = 0.0 if i == 0 else float(ep.t[i]) + half
        end = float(ep.t[-1]) + 1.0 if j == n else float(ep.t[j - 1]) - half  # at the end: past the last sample
        if j == n:
            start = float(ep.t[i]) + rules.idle_keep_s  # the whole half-second stays where the motion stopped
        if end > start:
            cuts.append(Cut('idle', start, end))
        i = j
    return cuts


def loop_cuts(ep, rules, grasp):
    """Dithering before the grasp: the left arm comes back to nearly the same pose with the gripper unchanged."""
    if not rules.loop_s or grasp is None:
        return []
    q, grip, t = ep.state[:grasp, LEFT], ep.state[:grasp, LEFT_GRIP], ep.t[:grasp]
    cuts, i = [], 0
    while i < len(q):
        near = np.flatnonzero((np.abs(q[i:] - q[i]).max(1) < rules.loop_rad) & (np.abs(grip[i:] - grip[i]) < JOIN_GRIP_RAD)) + i
        end = next((j for j in near[::-1] if t[j] - t[i] >= rules.loop_s and np.abs(q[i:j] - q[i]).max() > 2.5 * rules.loop_rad), None)
        if end is None:
            i += 1
            continue
        cuts.append(Cut('loop', float(t[i]), float(t[end])))
        i = int(end)
    return cuts


def find_dip(ep, rules, grasp):
    """(top, bottom, back) indices of the first dip of the left hand between the grasp and the right gripper closing, else None.

    A dip is down by dip_cm and up again by dip_cm, or back near the grasp height after being lifted; a descent alone is the
    normal way to the handover."""
    if not rules.dip_cm or grasp is None:
        return None
    other = first_grasp(ep, RIGHT_GRIP, after=ep.t[grasp])
    end = len(ep.t) if other is None else other
    z = (ep.left[grasp:end, 2] - ep.left[grasp, 2]) * 100.0  # cm above the grasp
    top = 0
    for i in range(1, len(z)):
        if z[i] > z[top]:
            top = i
            continue
        near_table = z[top] >= LIFTED_CM and z[i] < NEAR_GRASP_CM
        if z[top] - z[i] < rules.dip_cm and not near_table:
            continue
        rose = np.flatnonzero(z[i:] - np.minimum.accumulate(z[i:]) >= rules.dip_cm)
        if len(rose) or near_table:
            back = i + int(rose[0]) if len(rose) else len(z) - 1
            bottom = i + int(np.argmin(z[i:back + 1]))
            return grasp + top, grasp + bottom, grasp + back
    return None


def dip_cut(ep, rules, dip):
    """The cut that removes a dip which is a loop (the arm returns to the pose it left), else None."""
    top, bottom, back = dip
    q = ep.state[:, LEFT]
    after = np.arange(bottom + 1, min(back + 90, len(q)))
    best = None
    for i in range(max(top - 30, 0), bottom):
        if not len(after) or ep.left[i, 2] - ep.left[bottom, 2] < rules.dip_cm / 100.0:
            continue
        gaps = np.abs(q[after] - q[i]).max(1)
        k = int(np.argmin(gaps))
        if gaps[k] < rules.join_rad and (best is None or gaps[k] < best[0]):
            best = (gaps[k], i, int(after[k]))
    return None if best is None else Cut('dip', float(ep.t[best[1]]), float(ep.t[best[2]]))


def right_low_cm(ep, grasp):
    """How far (cm) the right hand went below the left grasp height, up to the grasp."""
    return float(ep.left[grasp, 2] - ep.right[:grasp + 1, 2].min()) * 100.0


def merged(cuts):
    """Overlapping cuts as one, in time order; each keeps the names of its rules."""
    out = []
    for cut in sorted(cuts, key=lambda c: c.start):
        if out and cut.start <= out[-1].end:
            last = out[-1]
            name = last.rule if cut.rule in last.rule.split('+') else last.rule + '+' + cut.rule
            out[-1] = Cut(name, last.start, max(last.end, cut.end))
        else:
            out.append(Cut(cut.rule, cut.start, cut.end))
    return out


def join_problem(ep, cut, rules):
    """Why joining the two sides of `cut` would make a jump, or '' (a cut at either end joins nothing)."""
    before = np.flatnonzero(ep.t < cut.start)
    after = np.flatnonzero(ep.t >= cut.end)
    if not len(before) or not len(after):
        return ''
    a, b = before[-1], after[0]
    grips = [LEFT_GRIP, RIGHT_GRIP]
    checks = (('arm', np.abs(ep.state[b, ARMS] - ep.state[a, ARMS]).max(), rules.join_rad),
              ('gripper', np.abs(ep.state[b, grips] - ep.state[a, grips]).max(), JOIN_GRIP_RAD),
              ('arm command', np.abs(ep.action[b, ARMS] - ep.action[a, ARMS]).max(), 2 * rules.join_rad),
              ('lift', abs(ep.lift[b] - ep.lift[a]), JOIN_LIFT_M))
    return next(('%s differs by %.3f (max %g)' % (name, gap, limit) for name, gap, limit in checks if gap > limit), '')


def plan_episode(ep, rules):
    """What to cut from one episode, or why to drop it."""
    plan = Plan([], [], [])
    grasp = first_grasp(ep, LEFT_GRIP)
    if grasp is None:
        plan.flags.append('no left grasp seen: only pauses are cut')
    cuts = idle_cuts(ep, rules) + loop_cuts(ep, rules, grasp)
    if grasp is not None and rules.right_low_cm:
        low = right_low_cm(ep, grasp)
        if low > rules.right_low_cm:
            plan.drop_rule = 'right_low'
            plan.drop = 'right hand %.1f cm below the left grasp height before the grasp (max %g)' % (low, rules.right_low_cm)
            return plan
    dip = find_dip(ep, rules, grasp)
    if dip:
        cut = dip_cut(ep, rules, dip)
        if cut is None or join_problem(ep, cut, rules):
            plan.drop_rule = 'dip'
            plan.drop = 'left hand dips after the grasp at %.1f s and no close poses to join' % ep.t[dip[1]]
            return plan
        plan.flags.append('dip at %.1f s cut' % ep.t[dip[1]])
        cuts.append(cut)
    for cut in cuts:  # one by one, so that a refused cut does not take a good one with it
        trial = merged(plan.cuts + [cut])
        why = next(filter(None, (join_problem(ep, part, rules) for part in trial)), '')
        if why:
            plan.refused.append((cut, why))
        else:
            plan.cuts = trial
    return plan


def free_motion(ep, cuts):
    """[(start, end)] that may run faster: outside the cuts, the grasp, the handover and the drop."""
    grasp = first_grasp(ep, LEFT_GRIP)
    if grasp is None:
        return []
    other = first_grasp(ep, RIGHT_GRIP, after=ep.t[grasp])
    if other is None:
        return []
    released = next((ep.t[i] for i in range(other, len(ep.t)) if ep.state[i, LEFT_GRIP] < CLOSED[LEFT_GRIP]), ep.t[other] + 3.0)
    dropped = next((ep.t[i] for i in range(other, len(ep.t)) if ep.state[i, RIGHT_GRIP] < CLOSED[RIGHT_GRIP]), ep.t[-1])
    keep = [(ep.t[grasp] - 2.0, ep.t[grasp] + 1.0), (ep.t[other] - 3.0, released + 1.0), (dropped - 2.0, dropped + 1.0)]
    spans, at = [], 0.0
    for start, end in sorted(keep + [(c.start, c.end) for c in cuts]):
        if start > at:
            spans.append((at, float(min(start, ep.t[-1]))))
        at = max(at, float(end))
    if ep.t[-1] > at:
        spans.append((at, float(ep.t[-1])))
    return [(a, b) for a, b in spans if b > a]


def retime(times, cuts, fast=(), speed=1.0):
    """(kept mask, new times) of one stream: the samples of the cuts go, the ones of the fast spans are thinned to
    1 / speed of them (so the rate stays), and the time of what is left is closed up."""
    times = np.asarray(times, dtype=float)
    keep = np.ones(len(times), bool)
    shift = np.zeros(len(times))
    for cut in cuts:
        keep &= ~((times >= cut.start) & (times < cut.end))
        shift += np.clip(times - cut.start, 0.0, cut.end - cut.start)
    if speed > 1.0:
        for start, end in fast:
            shift += np.clip(times - start, 0.0, end - start) * (1.0 - 1.0 / speed)
            for count, i in enumerate(np.flatnonzero((times >= start) & (times < end))):
                keep[i] &= int((count + 1) / speed) > int(count / speed)
    return keep, times - shift


def thin_frames(times, fps):
    """Kept mask of one camera: the frame nearest to each point of an `fps` grid. A camera that is not clearly faster than
    `fps` (or fps 0) keeps every frame."""
    times = np.asarray(times, dtype=float)
    keep = np.ones(len(times), bool)
    if not fps or len(times) < 2 or 1.0 / np.median(np.diff(times)) <= 1.2 * fps:
        return keep
    grid = times[0] + np.arange(int((times[-1] - times[0]) * fps + 0.5) + 1) / fps
    after = np.clip(np.searchsorted(times, grid), 1, len(times) - 1)
    nearest = np.where(grid - times[after - 1] <= times[after] - grid, after - 1, after)
    keep[:] = False
    keep[nearest] = True
    return keep


def smooth_arm(times, values, hand, cap_m):
    """`values` (N x 8: 7 joints and the gripper) with the joints averaged over about a frame; the hand moves at most cap_m.

    hand(i, joints) is the hand position (m) with the 7 joints of sample i. The gripper is left alone."""
    out = values.copy()
    for i, at in enumerate(times):
        lo, hi = np.searchsorted(times, [at - 3 * SMOOTH_SIGMA_S, at + 3 * SMOOTH_SIGMA_S])
        weight = np.exp(-0.5 * ((times[lo:hi] - at) / SMOOTH_SIGMA_S) ** 2)
        step = weight @ values[lo:hi, :7] / weight.sum() - values[i, :7]
        true = hand(i, values[i, :7])
        share = 1.0
        for _ in range(4):  # the hand is not linear in the joints: check the cut-back pose again
            gap = float(np.linalg.norm(hand(i, values[i, :7] + share * step) - true))
            if gap <= cap_m:
                break
            share *= 0.95 * cap_m / gap
        else:
            share = 0.0
        out[i, :7] = values[i, :7] + share * step
    return out
