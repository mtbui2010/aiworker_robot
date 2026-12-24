"""Saved episodes -> a LeRobot dataset made by the SAME exporter and settings as the real training set.

  <lerobot python> sim/handover/export_lerobot.py --episodes DIR --teleop ROBOT_TELEOP_DIR \\
      --manifest REAL_EXPORT_MANIFEST.json --out DATASET_DIR [--name sim_bin_green]

Each episode folder of run.py --save becomes a raw episode of the recorder's format (robot_teleop.raw/1); robot_teleop's
tools/export_lerobot.py then writes the dataset: same names, order, units, resampling, camera rotation and sizes as the
real manifest says. Only the images are read from the episode videos instead of jpg folders. Failed episodes are left out.
Needs a Python with lerobot, opencv and numpy (not mujoco).
"""
import argparse
import json
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np

CAMERAS = ("head", "wrist_l", "wrist_r")
DAY = "sim"


def raw_episode(episode, folder):
    """Write meta.json, streams.npz and DONE of one episode in the recorder's format."""
    meta = json.loads((episode / "meta.json").read_text())
    z = np.load(episode / "streams.npz")
    t = z["t"].astype(float)
    streams = {"state_t": t, "state": z["state"], "body_t": t, "body": z["body"]}
    for i, side in enumerate("lr"):
        streams[f"action_leader_{side}_t"] = t
        streams[f"action_leader_{side}"] = z["action"][:, i * 8:i * 8 + 8]
    for cam in CAMERAS:
        streams[f"{cam}_t"] = t
    folder.mkdir(parents=True)
    np.savez_compressed(folder / "streams.npz", **streams)
    (folder / "meta.json").write_text(json.dumps({
        "format": "robot_teleop.raw/1", "started_at": 0.0, "duration_s": float(t[-1]), "prompt": meta["prompt"],
        "robot": meta["robot"], "robot_type": meta["robot"], "fps": meta["fps"], "joint_names": meta["joint_names"],
        "body_joints": meta["body_joints"], "cameras": {c: "sim" for c in CAMERAS}, "label": "success"}))
    (folder / "DONE").write_text("")


class VideoFrames:
    """Frame i of an episode's camera video, read forwards (the exporter asks in order)."""

    def __init__(self):
        self.path, self.capture, self.index, self.frame = None, None, -1, None

    def get(self, path, index):
        if path != self.path or index < self.index:
            self.path, self.capture, self.index = path, cv2.VideoCapture(str(path)), -1
        while self.index < index:
            ok, frame = self.capture.read()
            if not ok:
                if self.frame is None:
                    raise ValueError(f"cannot read {path}")
                break  # past the last frame: hold it, as the exporter holds the latest camera frame
            self.index, self.frame = self.index + 1, frame
        return cv2.cvtColor(self.frame, cv2.COLOR_BGR2RGB)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--episodes", required=True, help="folder with ep_*/ written by run.py --save")
    parser.add_argument("--teleop", required=True, help="robot_teleop checkout (its export tool is used unchanged)")
    parser.add_argument("--manifest", required=True, help="export manifest of the real training set (read only)")
    parser.add_argument("--out", required=True, help="dataset folder (must not exist)")
    parser.add_argument("--name", default="sim_bin_green")
    parser.add_argument("--limit", type=int, help="stop after this many successful episodes")
    args = parser.parse_args()
    sys.path.insert(0, args.teleop)
    sys.path.insert(0, str(Path(args.teleop) / "tools"))
    import export_lerobot as real_tool

    manifest = json.loads(Path(args.manifest).read_text())
    videos = {c: VideoFrames() for c in CAMERAS}
    with tempfile.TemporaryDirectory(dir=Path(args.out).resolve().parent) as temp:
        data, sources, entries = Path(temp), {}, []
        for episode in sorted(Path(args.episodes).glob("ep_*")):
            meta = json.loads((episode / "meta.json").read_text())
            if not meta["verdict"]["success"]:
                print(f"left out {episode.name}: {meta['verdict']['reason']}")
                continue
            if args.limit and len(entries) == args.limit:
                break
            raw_episode(episode, data / "raw" / DAY / episode.name)
            sources[f"{DAY}/{episode.name}"] = episode
            entries.append({"id": f"{DAY}/{episode.name}", "prompt": meta["prompt"], "label": "success", "trim_start_s": 0.0,
                            "trim_end_s": None})
        if not entries:
            raise SystemExit("no successful episode to export")
        manifest.update({"name": args.name, "episodes": entries, "note": "MuJoCo sim episodes (sim/handover)"})
        (data / "exports").mkdir()
        path = data / "exports" / f"{args.name}.json"
        path.write_text(json.dumps(manifest, indent=1))
        rotate, cameras = manifest.get("rotate"), real_tool.cameras_of(manifest)

        def read(jpg, cam, mode):
            folder = Path(jpg).parent.parent
            image = videos[cam].get(sources[f"{DAY}/{folder.name}"] / f"{cam}.mp4", int(Path(jpg).stem))
            image = real_tool.X.rotate_image(image, (rotate or {}).get(cam, 0))  # as read_image of the tool does
            size = real_tool.image_size(cam, None, rotate, cameras)
            return image if (image.shape[1], image.shape[0]) == size else cv2.resize(image, size, interpolation=cv2.INTER_AREA)

        code = real_tool.main(["--data", str(data), "--manifest", str(path), "--out", str(Path(args.out).resolve())],
                              image_reader=read)
        if code == 0:  # which sim folder (with its scene_state.npz) each dataset episode came from
            index = {i: str(sources[e["id"]].resolve()) for i, e in enumerate(entries)}
            (Path(args.out) / "meta/sim_episodes.json").write_text(json.dumps(index, indent=1))
    raise SystemExit(code)


if __name__ == "__main__":
    main()
