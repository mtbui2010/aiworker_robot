"""Sim against the real demos, same measure on both: lag, speed, phase times, joint and hand paths, key poses.

  python sim/handover/fidelity.py [--gpu]      writes sim/out/handover/fidelity.md and its pictures

Every real episode of 2026-12-23 is paired with a sim episode that has its bottle where the real hand took it and its
box under the real release point. The same event detector runs on both. 2026-12-18 is added for lag and times.
Joint errors are in degrees, gripper joints included where named. Targets are the owner's: lag within 0.1 s, speed and
phase times within 25 %, key poses inside the real spread or within 5 degrees.
"""
import argparse
import sys
from multiprocessing import get_context
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from handover import gl  # noqa: E402

PHASES = ("reach", "grasp", "lift", "hand-over", "carry", "release")
ARM = [i for i in range(16) if i not in (7, 15)]
RATE = 15


def resample(t, values, times):
    import numpy as np

    return np.stack([np.interp(times, t, values[:, j]) for j in range(values.shape[1])], 1)


def real_episode(folder):
    """One recorded demo on a 15 Hz grid: state, command (the filtered leader)."""
    import numpy as np

    z = np.load(folder / "streams.npz")
    t0 = z["state_t"][0]
    end = min(z["state_t"][-1], z["action_leader_l_t"][-1], z["action_leader_r_t"][-1]) - t0
    times = np.arange(0, end, 1 / RATE)
    state = resample(z["state_t"] - t0, z["state"], times)
    command = np.concatenate([resample(z[f"action_leader_{s}_t"] - t0, z[f"action_leader_{s}"], times) for s in "lr"], 1)
    return {"name": folder.name, "t": times, "state": state, "action": command, "body": z["body"][0]}


def first_index(mask, after=0):
    import numpy as np

    hit = np.flatnonzero(mask[after:])
    return after + int(hit[0]) if len(hit) else len(mask) - 1


def events(ep, hand_z):
    """Sample indices of the phase borders, from commands, gripper states and the left hand's height."""
    import numpy as np

    s, a = ep["state"], ep["action"]
    start = first_index(np.abs(a - a[0]).max(1) > 0.02)
    close_cmd = first_index(a[:, 7] > 0.1)
    closed = first_index(s[:, 7] > 0.45)
    lift = first_index(hand_z > hand_z[closed] + 0.02, closed)
    up = first_index(hand_z > hand_z[closed] + 0.20, lift)
    right_closed = first_index(s[:, 15] > 0.45, up)
    left_open = first_index(a[:, 7] < 0.5, right_closed)
    right_open = first_index(a[:, 15] < 0.5, left_open)
    borders = [start, close_cmd, lift, up, left_open, right_open, len(s) - 1]
    named = {"start": start, "before_grasp": max(start, close_cmd - 4), "grasp_closed": min(closed + 9, len(s) - 1),
             "hand-over": min(right_closed + 9, len(s) - 1), "release": min(right_open + 3, len(s) - 1)}
    return [int(b) for b in np.maximum.accumulate(borders)], named


class Kinematics:
    """Grasp points of both hands for recorded joint values."""

    def __init__(self, config):
        import mujoco
        import numpy as np

        from handover import replay
        from handover.world import build_model

        self.mujoco, self.np, self.replay = mujoco, np, replay
        self.model = build_model(config, config["task"]["bottle_positions"][0], config["box"]["nominal_pose"])
        self.data = mujoco.MjData(self.model)
        self.grasp = np.array(config["task"]["grasp_point_link7"])

    def hands(self, states, body):
        out = self.np.zeros((len(states), 2, 3))
        for k, state in enumerate(states):
            self.replay.set_robot(self.model, self.data, state, body)
            for i, side in enumerate("lr"):
                link = self.model.body(f"arm_{side}_link7").id
                out[k, i] = self.data.xpos[link] + self.data.xmat[link].reshape(3, 3) @ self.grasp
        return out


def lag_fit(episodes):
    """Per arm joint: (time constant, dead time, rmse) of a first-order follower fitted command -> state."""
    import numpy as np

    taus, delays = np.arange(0.30, 1.21, 0.05), (0.0, 0.03, 0.06, 0.1, 0.15, 0.2)
    out = {}
    for j in ARM:
        fits = []
        for ep in episodes:
            t = np.arange(0, ep["t"][-1], 0.01)
            state = np.interp(t, ep["t"], ep["state"][:, j])
            command = np.interp(t, ep["t"], ep["action"][:, j])
            if np.ptp(command) < 0.3:
                continue
            shifted = np.stack([np.r_[np.full(int(d * 100), command[0]), command[: len(t) - int(d * 100)]] for d in delays], 1)
            alpha = 0.01 / (taus + 0.01)
            y = np.full((len(delays), len(taus)), state[0])
            error = np.zeros_like(y)
            for i in range(1, len(t)):
                y += alpha[None, :] * (shifted[i][:, None] - y)
                if i >= 200:
                    error += (y - state[i]) ** 2
            d, k = np.unravel_index(np.argmin(error), error.shape)
            fits.append((taus[k], delays[d], np.sqrt(error[d, k] / (len(t) - 200))))
        if fits:
            out[j] = np.median(np.array(fits), axis=0)
    return out


def shift_lag(episodes):
    """The delay (s) at which the commands best match the measured arm joints (the measure of check_dataset.py)."""
    import numpy as np

    errors = [np.mean([np.mean((e["state"][k:][:, ARM] - e["action"][: len(e["action"]) - k][:, ARM]) ** 2)
                       for e in episodes]) for k in range(31)]
    return int(np.argmin(errors)) / RATE


def speeds(episodes):
    """Per joint: median and 95th percentile speed (deg/s) over the samples where that joint moves."""
    import numpy as np

    all_speed = np.degrees(np.abs(np.concatenate([np.diff(e["state"], axis=0) for e in episodes])) * RATE)
    out = []
    for j in range(16):
        moving = all_speed[:, j][all_speed[:, j] > 1.0]
        out.append((np.median(moving), np.percentile(moving, 95)) if len(moving) else (0.0, 0.0))
    return np.array(out)


def durations(episodes):
    import numpy as np

    return np.array([np.diff(e["borders"]) / RATE for e in episodes])


def aligned(episodes, key, points=24):
    """(episodes, phases*points, columns): each phase of each episode resampled to the same number of samples."""
    import numpy as np

    out = []
    for e in episodes:
        values = e[key].reshape(len(e["t"]), -1)
        parts = []
        for a, b in zip(e["borders"], e["borders"][1:]):
            at = np.linspace(a, max(b, a), points)
            parts.append(np.stack([np.interp(at, np.arange(len(values)), values[:, j]) for j in range(values.shape[1])], 1))
        out.append(np.concatenate(parts))
    return np.array(out)


def plot_joints(real, sim, names, out):
    """One small chart per joint: real median with its 10-90 % band (grey), sim median (red), phase borders."""
    import cv2
    import numpy as np

    w, h, cols = 460, 190, 4
    canvas = np.full((h * ((len(names) + cols - 1) // cols), w * cols, 3), 255, np.uint8)
    r, s = np.degrees(real), np.degrees(sim)
    for j, name in enumerate(names):
        x0, y0 = (j % cols) * w, (j // cols) * h
        band = np.percentile(r[:, :, j], [10, 50, 90], axis=0)
        mid = np.median(s[:, :, j], axis=0)
        low, high = min(band.min(), mid.min()) - 2, max(band.max(), mid.max()) + 2
        xs = x0 + 8 + np.arange(len(mid)) * (w - 16) / (len(mid) - 1)
        line = lambda v: np.stack([xs, y0 + h - 12 - (v - low) / (high - low) * (h - 36)], 1).astype(np.int32)  # noqa: E731
        cv2.fillPoly(canvas, [np.concatenate([line(band[0]), line(band[2])[::-1]])], (215, 215, 215))
        cv2.polylines(canvas, [line(band[1])], False, (60, 60, 60), 1, cv2.LINE_AA)
        cv2.polylines(canvas, [line(mid)], False, (40, 40, 220), 2, cv2.LINE_AA)
        for k in range(1, len(PHASES)):
            x = int(xs[k * len(mid) // len(PHASES)])
            cv2.line(canvas, (x, y0 + 24), (x, y0 + h - 10), (200, 170, 120), 1)
        cv2.putText(canvas, f"{name}  [{low:.0f}, {high:.0f}] deg", (x0 + 8, y0 + 16), cv2.FONT_HERSHEY_SIMPLEX, 0.45,
                    (0, 0, 0), 1, cv2.LINE_AA)
    cv2.imwrite(str(out), canvas)


def open_loop(config, reals, kinematics):
    """Feed a real episode's own commands to the sim robot (through its lag) and compare with what the real one did."""
    import mujoco
    import numpy as np

    from handover.episode import CONTROL_HZ, SUBSTEPS, Episode
    from handover.world import ARM_JOINTS, GRIPPER_JOINT, STATE_NAMES

    errors, hand_errors = [], []
    for real in reals:
        ep = Episode(config, [3.0, -3.0], config["box"]["nominal_pose"])  # no bottle in reach: joints only
        model, data = ep.model, ep.data
        names = [n for side in "lr" for n in ARM_JOINTS[side] + [GRIPPER_JOINT[side]]]
        acts = [model.actuator(n).id for n in names]
        qadr = [model.joint(n).qposadr[0] for n in STATE_NAMES]
        data.qpos[qadr] = real["state"][0]
        cfg = config["control"]
        from handover.episode import Lag

        lag = Lag(real["action"][0], ([cfg["arm_tau_s"]] * 7 + [cfg["gripper_tau_s"]]) * 2, cfg["delay_s"])
        sim = []
        for tick in range(int(real["t"][-1] * CONTROL_HZ)):
            now = tick / CONTROL_HZ
            if tick % (CONTROL_HZ // RATE) == 0:
                sim.append(data.qpos[qadr].copy())
            command = np.array([np.interp(now, real["t"], real["action"][:, j]) for j in range(16)])
            data.ctrl[acts] = lag(command)
            mujoco.mj_step(model, data, nstep=SUBSTEPS)
        sim = np.array(sim)
        n = min(len(sim), len(real["state"]))
        errors.append(np.sqrt(np.mean((sim[:n] - real["state"][:n]) ** 2, axis=0)))
        a = kinematics.hands(sim[:n:3], real["body"])
        b = kinematics.hands(real["state"][:n:3], real["body"])
        hand_errors.append(np.linalg.norm(a - b, axis=2).mean(0) * 100)
    return np.degrees(np.mean(errors, axis=0)), np.mean(hand_errors, axis=0)


def sim_episode(job):
    """A sim episode with the bottle and box where one real demo had them (physics only)."""
    import numpy as np

    from handover.config import load_config
    from handover.episode import Episode

    config = load_config()
    ep = Episode(config, job["bottle"], job["box"])
    verdict = ep.run()
    z = ep.arrays()
    return {"name": job["name"], "t": z["t"], "state": z["state"], "action": z["action"], "body": z["body"][0],
            "success": verdict["success"], "bottle": job["bottle"], "box": job["box"]}


def key_pictures(config, job, real, sim_named_times, out):
    """Real next to sim at the key moments, three cameras; the sim frames come from a sim episode, not a replay."""
    import cv2
    import numpy as np

    from handover import replay, textures
    from handover.config import data_dir
    from handover.episode import Episode
    from handover.realism import ImagePipeline
    from handover.record import Cameras

    found, gains = textures.build(config)
    demo = replay.Demo(data_dir(config) / job["name"])
    episode = Episode(config, job["bottle"], job["box"], found)
    cameras, grabbed = Cameras(episode.model, config), {}

    def grab(ep):
        for label, when in sim_named_times.items():
            if label not in grabbed and ep.t >= when - 1e-6:
                grabbed[label] = {n: cameras.render(ep.data, n) for n in ("head_cam", "wrist_l_cam", "wrist_r_cam")}

    episode.run(on_sample=grab)
    cameras.close()
    rows = []
    for label, frames in grabbed.items():
        cells = []
        for stream, name in (("head", "head_cam"), ("wrist_l", "wrist_l_cam"), ("wrist_r", "wrist_r_cam")):
            pipe = ImagePipeline(config["look"][name], (gains or {}).get(name), {}, name, 0)
            pair = (("real", cv2.imread(str(demo.frame_path(stream, real["moments"][label])))),
                    ("sim", cv2.cvtColor(pipe(frames[name]), cv2.COLOR_RGB2BGR)))
            for title, image in pair:
                image = cv2.resize(image, (image.shape[1] * 240 // image.shape[0], 240))
                cv2.putText(image, f"{title} {stream} {label}", (6, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1)
                cells.append(image)
            cells.append(np.full((240, 6, 3), 255, np.uint8))
        rows.append(np.hstack(cells))
        rows.append(np.full((6, rows[-1].shape[1], 3), 255, np.uint8))
    cv2.imwrite(str(out), np.vstack(rows))


def table(header, rows):
    return ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)] + ["| " + " | ".join(map(str, r)) + " |" for r in rows]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--gpu", action="store_true", help="render the pictures on the GPU (default: CPU)")
    parser.add_argument("--jobs", type=int, default=8)
    args = parser.parse_args()
    gl.setup(args.gpu)
    import numpy as np

    from handover.config import OUT_DIR, data_dir, load_config
    from handover.world import STATE_NAMES

    config = load_config()
    root = data_dir(config)
    other = root.parents[2] / "bin_bottle_261218/raw/2026-12-18"
    kin = Kinematics(config)
    reals = [real_episode(p) for p in sorted(root.glob("ep_*"))]
    older = [real_episode(p) for p in sorted(other.glob("ep_*"))] if other.is_dir() else []
    jobs = []
    for real in reals + older:
        real["hands"] = kin.hands(real["state"], real["body"])
        real["borders"], named = events(real, real["hands"][:, 0, 2])
        real["moments"] = {k: real["t"][i] for k, i in named.items()}
        real["named"] = named
    for real in reals:
        closed = first_index(real["state"][:, 7] > 0.45)
        bottle = real["hands"][min(closed + 3, len(real["t"]) - 1), 0, :2]
        box = real["hands"][real["named"]["release"], 1, :2]
        jobs.append({"name": real["name"], "bottle": [float(v) for v in bottle],
                     "box": [float(box[0]), float(box[1]), config["box"]["nominal_pose"][2]]})
    with get_context("spawn").Pool(args.jobs) as pool:
        sims = pool.map(sim_episode, jobs)
    for sim in sims:
        sim["hands"] = kin.hands(sim["state"], sim["body"])
        sim["borders"], named = events(sim, sim["hands"][:, 0, 2])
        sim["named"] = named

    out = OUT_DIR
    out.mkdir(parents=True, exist_ok=True)
    names = [STATE_NAMES[j].replace("_joint", " j") for j in range(16)]
    text = ["# Sim against the real demos", "",
            f"Real: {len(reals)} episodes of 2026-12-23, {len(older)} of 2026-12-18. Sim: {len(sims)} episodes, bottle and box",
            f"placed as in each 12-23 episode ({sum(s['success'] for s in sims)}/{len(sims)} successful). Same code measures both.", ""]
    verdicts = []

    # 1. lag
    fit_r, fit_o, fit_s = lag_fit(reals), lag_fit(older), lag_fit(sims)
    rows, worst = [], 0.0
    for j in ARM:
        if j not in fit_r or j not in fit_s:
            rows.append([names[j], "not moving enough to fit", "", "", "", ""])
            continue
        real_total, sim_total = fit_r[j][0] + fit_r[j][1], fit_s[j][0] + fit_s[j][1]
        worst = max(worst, abs(real_total - sim_total))
        older_cell = f"{fit_o[j][0]:.2f} + {fit_o[j][1]:.2f}" if j in fit_o else "-"
        rows.append([names[j], f"{fit_r[j][0]:.2f} + {fit_r[j][1]:.2f}", older_cell, f"{fit_s[j][0]:.2f} + {fit_s[j][1]:.2f}",
                     f"{sim_total - real_total:+.2f}", f"{fit_r[j][2]:.4f} / {fit_s[j][2]:.4f}"])
    frame = [shift_lag(reals), shift_lag(older) if older else None, shift_lag(sims)]
    verdicts.append(("1. lag within 0.1 s", worst <= 0.1 + 1e-9, f"worst joint {worst:.2f} s; frame-shift lag real {frame[0]:.2f} "
                     f"(12-18 {frame[1]:.2f}), sim {frame[2]:.2f} s"))
    text += ["## 1. Command-to-state lag: time constant + dead time (s)", ""]
    text += table(["joint", "real 12-23", "real 12-18", "sim", "sim - real", "fit rmse rad real/sim"], rows) + [""]

    # 2. speed and phase times
    sp_r, sp_s = speeds(reals), speeds(sims)
    rows, misses = [], []
    for j in range(16):
        ratio = [sp_s[j, k] / sp_r[j, k] - 1 if sp_r[j, k] else 0 for k in (0, 1)]
        flag = "" if max(map(abs, ratio)) <= 0.25 else "MISS"
        if flag:
            misses.append(names[j])
        rows.append([names[j], f"{sp_r[j, 0]:.1f} / {sp_r[j, 1]:.1f}", f"{sp_s[j, 0]:.1f} / {sp_s[j, 1]:.1f}",
                     f"{ratio[0]:+.0%} / {ratio[1]:+.0%}", flag])
    text += ["## 2. Speed while moving (deg/s, median / 95th percentile)", ""]
    text += table(["joint", "real", "sim", "sim vs real", ""], rows) + [""]
    d_r, d_s = np.median(durations(reals), 0), np.median(durations(sims), 0)
    d_o = np.median(durations(older), 0) if older else d_r * np.nan
    rows, late = [], []
    for k, phase in enumerate(PHASES):
        ratio = d_s[k] / d_r[k] - 1
        if abs(ratio) > 0.25:
            late.append(phase)
        spread = np.percentile(durations(reals)[:, k], [10, 90])
        rows.append([phase, f"{d_r[k]:.1f} ({spread[0]:.1f}-{spread[1]:.1f})", f"{d_o[k]:.1f}", f"{d_s[k]:.1f}", f"{ratio:+.0%}",
                     "MISS" if abs(ratio) > 0.25 else ""])
    total = [np.median([(e["borders"][-1] - e["borders"][0]) / RATE for e in group]) for group in (reals, older or reals, sims)]
    rows.append(["total", f"{total[0]:.1f}", f"{total[1]:.1f}", f"{total[2]:.1f}", f"{total[2] / total[0] - 1:+.0%}", ""])
    text += ["## Phase times (s, median; real spread 10-90 %)", ""]
    text += table(["phase", "real 12-23", "real 12-18", "sim", "sim vs real", ""], rows) + [""]
    verdicts.append(("2a. phase times within 25 %", not late, "all six" if not late else "miss: " + ", ".join(late)))
    verdicts.append(("2b. joint speeds within 25 %", not misses, f"{16 - len(misses)}/16 joints inside" + (
        "; miss: " + ", ".join(misses) if misses else "")))

    # 3. trajectories
    a_r, a_s = aligned(reals, "state"), aligned(sims, "state")
    plot_joints(a_r, a_s, names, out / "fidelity_joints.png")
    pairs = {r["name"]: i for i, r in enumerate(reals)}
    order = [pairs[s["name"]] for s in sims]
    error = np.degrees(np.abs(a_s - a_r[order]).mean(axis=(0, 1)))
    median_error = np.degrees(np.abs(np.median(a_s, 0) - np.median(a_r, 0)).mean(0))
    h_r, h_s = aligned(reals, "hands"), aligned(sims, "hands")
    gap = np.linalg.norm((h_s - h_r[order]).reshape(len(sims), -1, 2, 3), axis=3) * 100
    loop, loop_hand = open_loop(config, reals[:6], kin)
    text += ["## 3. Trajectories, aligned by phase (plots: fidelity_joints.png)", "",
             "Paired = same bottle and box as that real episode. Median = sim median path against real median path.", ""]
    text += table(["joint", "paired mean error deg", "median-path error deg", "open-loop replay rmse deg"],
                  [[names[j], f"{error[j]:.1f}", f"{median_error[j]:.1f}", f"{loop[j]:.2f}"] for j in range(16)]) + [""]
    rows = []
    for k, phase in enumerate(PHASES):
        part = gap[:, k * 24:(k + 1) * 24]
        rows.append([phase, f"{np.mean(part[..., 0]):.1f}", f"{np.mean(part[..., 1]):.1f}"])
    rows.append(["all", f"{gap[..., 0].mean():.1f}", f"{gap[..., 1].mean():.1f}"])
    text += ["Hand (grasp point) path gap, paired, cm:", ""] + table(["phase", "left", "right"], rows) + [""]
    text += [f"Open loop (6 real command sequences through the sim robot): hand gap {loop_hand[0]:.1f} cm left, "
             f"{loop_hand[1]:.1f} cm right.", ""]

    # 4. poses
    text += ["## 4. Poses and ranges", ""]
    start_r = np.degrees(np.median([r["state"][0] for r in reals], 0))
    start_s = np.degrees(sims[0]["state"][0])
    start_gap = np.abs(start_s - start_r)[ARM].max()
    verdicts.append(("4a. start pose = ready_back", start_gap <= 5, f"largest joint gap {start_gap:.2f} deg"))
    rows = []
    for j in range(16):
        r_all = np.degrees(np.concatenate([r["state"][:, j] for r in reals]))
        s_all = np.degrees(np.concatenate([s["state"][:, j] for s in sims]))
        rows.append([names[j], f"{start_r[j]:.1f} / {start_s[j]:.1f}", f"{r_all.min():.0f}..{r_all.max():.0f}",
                     f"{s_all.min():.0f}..{s_all.max():.0f}"])
    text += table(["joint", "start deg real/sim", "real range deg", "sim range deg"], rows) + [""]
    for label, key, side in (("grasp (left arm)", "grasp_closed", 0), ("hand-over (both arms)", "hand-over", None),
                             ("release (right arm)", "release", 1)):
        joints = ARM if side is None else ARM[side * 7:side * 7 + 7]
        pose_r = np.degrees(np.array([r["state"][r["named"][key]] for r in reals]))
        pose_s = np.degrees(np.array([s["state"][s["named"][key]] for s in sims]))
        rows, outside = [], []
        for j in joints:
            low, high = np.percentile(pose_r[:, j], [5, 95])
            mid_r, mid_s = np.median(pose_r[:, j]), np.median(pose_s[:, j])
            ok = low <= mid_s <= high or abs(mid_s - mid_r) <= 5
            if not ok:
                outside.append(f"{names[j]} {mid_s - mid_r:+.0f}")
            rows.append([names[j], f"{mid_r:.1f} ({low:.0f}..{high:.0f})", f"{mid_s:.1f}", f"{mid_s - mid_r:+.1f}",
                         "" if ok else "MISS"])
        hands = [np.median([e["hands"][e["named"][key]] for e in group], 0) * 100 for group in (reals, sims)]
        cm = np.linalg.norm(hands[1] - hands[0], axis=1)
        verdicts.append((f"4b. {label} pose", not outside, f"hand gap {cm[0]:.1f} / {cm[1]:.1f} cm (left / right)" + (
            "; outside: " + ", ".join(outside) if outside else "")))
        text += [f"### {label}: median hand gap left {cm[0]:.1f} cm, right {cm[1]:.1f} cm", ""]
        text += table(["joint", "real median (5-95 %)", "sim median", "sim - real", ""], rows) + [""]

    # 5. pictures, from the sim episode matched to ep_0001
    first = next(i for i, s in enumerate(sims) if s["name"] == "ep_0001")
    moments = {k: float(sims[first]["t"][i]) for k, i in sims[first]["named"].items()}
    key_pictures(config, jobs[first], reals[pairs["ep_0001"]], moments, out / "fidelity_moments.jpg")
    text += ["## 5. Key moments, real next to sim: fidelity_moments.jpg", ""]
    head = ["## Targets", ""] + table(["target", "result", "numbers"],
                                      [[n, "pass" if ok else "MISS", d] for n, ok, d in verdicts]) + [""]
    (out / "fidelity.md").write_text("\n".join(text[:5] + head + text[5:]) + "\n")
    print("\n".join(head))
    print(out / "fidelity.md")


if __name__ == "__main__":
    main()
