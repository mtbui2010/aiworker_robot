"""Compare a sim LeRobot dataset with the real training set: features, task, export settings, value ranges, lag.

  <lerobot python> sim/handover/check_dataset.py SIM_DATASET REAL_DATASET [FRAMES.jpg]   (datasets are only read)

Exit 1 when the format differs. Ranges and the lag are printed for a person to judge.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

FORMAT_KEYS = ("dtype", "shape", "names")
VIDEO_KEYS = ("video.height", "video.width", "video.codec", "video.pix_fmt", "video.fps")


def load(folder):
    info = json.loads((folder / "meta/info.json").read_text())
    export = folder / "meta/kcare_export.json"
    export = json.loads(export.read_text()) if export.is_file() else {}
    tables = [pq.read_table(p) for p in sorted((folder / "data").rglob("*.parquet"))]
    column = lambda name: np.concatenate([np.stack(t[name].to_numpy(zero_copy_only=False)) for t in tables])  # noqa: E731
    episodes = np.concatenate([t["episode_index"].to_numpy() for t in tables])
    tasks = pq.read_table(folder / "meta/tasks.parquet").to_pydict()
    return info, export, column("observation.state"), column("action"), episodes, sorted(str(v) for k in tasks for v in tasks[k])


def format_differences(sim, real):
    out = [f"{key}: {sim[0].get(key)!r} != {real[0].get(key)!r}" for key in ("codebase_version", "fps", "robot_type")
           if sim[0].get(key) != real[0].get(key)]
    for name in sorted(set(sim[0]["features"]) | set(real[0]["features"])):
        a, b = sim[0]["features"].get(name), real[0]["features"].get(name)
        if a is None or b is None:
            out.append(f"feature {name} only in {'the real' if a is None else 'the sim'} set")
            continue
        out += [f"{name}.{key}: {a.get(key)} != {b.get(key)}" for key in FORMAT_KEYS if a.get(key) != b.get(key)]
        out += [f"{name}.{key}: {a['info'].get(key)} != {b['info'].get(key)}" for key in VIDEO_KEYS
                if "info" in a and a["info"].get(key) != b.get("info", {}).get(key)]
    out += [f"export {key}: {sim[1].get(key)} != {real[1].get(key)}" for key in ("fps", "action", "rotate", "crop", "cameras")
            if sim[1].get(key) != real[1].get(key)]
    return out + ([] if sim[5] == real[5] else [f"tasks {sim[5]} != {real[5]}"])


def lag_seconds(state, action, episodes, fps=15):
    """The delay (s) at which the arm commands best match the measured arm joints."""
    arm = [i for i in range(16) if i not in (7, 15)]
    errors = []
    for shift in range(0, 31):
        same = episodes[shift:] == episodes[:len(episodes) - shift]
        errors.append(np.mean((state[shift:][same][:, arm] - action[:len(action) - shift][same][:, arm]) ** 2))
    return int(np.argmin(errors)) / fps


def sheet(sim_folder, real_folder, out):
    """Frames decoded through LeRobotDataset (as a training run loads them): sim rows over real rows, per camera."""
    import cv2
    from lerobot.datasets.lerobot_dataset import LeRobotDataset

    rows = []
    for label, folder in (("sim", sim_folder), ("real", real_folder)):
        data = LeRobotDataset(f"local/{folder.name}", root=folder, video_backend="pyav")
        starts = np.flatnonzero(np.r_[True, np.diff(np.array(data.hf_dataset["episode_index"])) != 0, True])
        picks = np.linspace(0, len(starts) - 2, 3).astype(int)  # first, middle and last episode
        for episode in picks:
            cells = []
            for share in (0.0, 0.42, 0.72, 0.99):  # start, grasp, hand-over, release
                index = int(starts[episode] + share * (starts[episode + 1] - starts[episode] - 1))
                item = data[index]
                for camera in ("head", "wrist_l", "wrist_r"):
                    image = (item[f"observation.images.{camera}"].numpy().transpose(1, 2, 0) * 255).astype(np.uint8)[..., ::-1]
                    image = cv2.resize(image, (image.shape[1] * 200 // image.shape[0], 200))
                    cv2.putText(image, f"{label} ep{episode} {camera}", (4, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.45,
                                (0, 255, 255), 1)
                    cells.append(image)
            rows.append(np.hstack(cells))
        rows.append(np.full((8, rows[-1].shape[1], 3), 255, np.uint8))
    cv2.imwrite(str(out), np.vstack(rows))
    print(f"decoded frames of both sets -> {out}")


def main():
    sim, real = (load(Path(p)) for p in sys.argv[1:3])
    if len(sys.argv) > 3:
        sheet(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
    differences = format_differences(sim, real)
    print("format:", "same as the real set" if not differences else differences)
    for label, (info, _, state, action, episodes, _) in (("sim", sim), ("real", real)):
        first = np.flatnonzero(np.r_[True, np.diff(episodes) != 0])
        print(f"{label}: {info['total_episodes']} episodes, {info['total_frames']} frames, "
              f"{info['total_frames'] / info['total_episodes'] / info['fps']:.1f} s each, state lags action by "
              f"{lag_seconds(state, action, episodes):.2f} s")
        print(f"  first state (median) {np.round(np.median(state[first], 0), 2).tolist()}")
    print("per joint, sim min..max | real min..max (state)")
    for i, name in enumerate(sim[0]["features"]["observation.state"]["names"]):
        print(f"  {name:18s} {sim[2][:, i].min():6.2f}..{sim[2][:, i].max():5.2f} | {real[2][:, i].min():6.2f}..{real[2][:, i].max():5.2f}")
    sys.exit(1 if differences else 0)


if __name__ == "__main__":
    main()
