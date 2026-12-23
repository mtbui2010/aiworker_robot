"""Turn a recorded episode folder into a make-panel-video SPEC (and run its composer) or into a contact sheet.

  python sim/handover/video.py EPISODE_DIR --composer .../make-panel-video/scripts/panel_video.py
  python sim/handover/video.py EPISODE_DIR --sheet sim/out/handover/sheet.jpg

Everything shown comes from the episode's own files: the camera videos, the stage times, the judge's events and verdict.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

CAMERAS = {"head": "head", "wrist_l": "wrist left", "wrist_r": "wrist right", "overview": "overview (not a robot camera)"}
# shown step -> (expert stages it covers, judge event that must have happened by its end)
STEPS = [("reach", ("reach", "advance", "settle_grasp"), None), ("grasp (left)", ("close",), "held_by_left"),
         ("lift", ("lift",), "held_by_left"),
         ("handover left to right", ("carry_to_handover", "settle_carry", "approach_right", "settle_right", "close_right",
                                     "open_left"), "held_by_right"),
         ("carry to the box", ("carry_to_box", "settle_drop"), "held_by_right"),
         ("release", ("open_right", "retreat_right"), "success")]
LAYOUT = [[["head"], ["wrist_l", "wrist_r"]], [["overview"], ["steps"], ["judge"], ["status"]]]


def _load(folder):
    meta = json.loads((folder / "meta.json").read_text())
    z = np.load(folder / "streams.npz")
    return meta, z["t"], z["bottle"]


def _step_windows(meta, end):
    starts = dict(meta["stages"])
    names = [name for name, _ in meta["stages"]]
    out = []
    for label, stages, needs in STEPS:
        first = starts[stages[0]]
        after = names.index(stages[-1]) + 1
        out.append((label, first, starts[names[after]] if after < len(names) else end, needs))
    return out


def timeline(meta, t, bottle):
    events = {name: when for when, name in meta["verdict"]["events"]}
    end = float(t[-1])
    windows = _step_windows(meta, end)
    ops = []
    for now in sorted({0.0, *(w[1] for w in windows), *(w[2] for w in windows)}):
        steps = []
        for label, first, last, needs in windows:
            if now < first:
                state = "todo"
            elif now < last:
                state = "run"
            else:
                # a hold is confirmed a moment after the step that made it; one that never happens marks that step failed
                ok = meta["verdict"]["success"] if needs == "success" else needs is None or needs in events
                state = "ok" if ok else "fail"
            steps.append([label, state])
        ops.append({"t": now, "panel": "steps", "op": "set", "steps": steps})
    for when, name in meta["verdict"]["events"]:
        ops.append({"t": when, "panel": "judge", "op": "add", "text": f"{when:5.1f} s  {name.replace('_', ' ')}"})
    for second in np.arange(0.0, end + 0.01, 0.5):
        x, y, z = bottle[min(int(np.searchsorted(t, second)), len(t) - 1)]
        ops.append({"t": float(second), "op": "status", "text": "sim",
                    "lines": [f"bottle centre x {x:.3f}  y {y:.3f}  z {z:.3f} m", f"table {meta['table_height_m']:.3f} m, "
                              f"seed {meta['seed']}"]})
    return ops


def spec(folder):
    folder = Path(folder).resolve()
    meta, t, bottle = _load(folder)
    verdict = meta["verdict"]
    text = ("TRUE sim state: SUCCESS - left held, right held, bottle at rest in the box" if verdict["success"]
            else f"TRUE sim state: FAIL - {verdict['reason']}")
    panels = {name: {"type": "stream", "file": str(folder / f"{name}.mp4"), "label": label} for name, label in CAMERAS.items()}
    panels["steps"] = {"type": "steps", "title": "stages of the scripted expert", "size": 24}
    panels["judge"] = {"type": "text", "title": "judge events (sim state)", "size": 24}
    panels["status"] = {"type": "status"}
    return {"size": [1920, 1080], "fps": 15, "speed": 2, "layout": LAYOUT, "col_weights": [3, 2],
            "row_weights": [[1.6, 1], [1.5, 1.05, 0.75, 0.6]], "panels": panels, "timeline": timeline(meta, t, bottle),
            "banner": {"t_from": float(t[-1]) - 4.0, "panel": "judge", "text": text,
                       "color": [25, 110, 45] if verdict["success"] else [150, 30, 30]}}


def contact_sheet(folder, out, moments=8):
    """One row per camera, one column per moment spread over the episode (stage ends)."""
    folder = Path(folder)
    meta, t, _ = _load(folder)
    ends = [when for _, when in meta["stages"][1:]] + [float(t[-1])]  # a stage ends where the next starts
    names = [name for name, _ in meta["stages"]]
    wanted = ["settle_grasp", "close", "lift", "close_right", "open_left", "carry_to_box", "open_right",
              "retreat_right"][:moments]
    rows = []
    for stream in CAMERAS:
        capture = cv2.VideoCapture(str(folder / f"{stream}.mp4"))
        count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        cells = []
        for name in wanted:
            index = min(count - 1, int(ends[names.index(name)] * meta["fps"]) - 1)
            capture.set(cv2.CAP_PROP_POS_FRAMES, index)
            ok, frame = capture.read()
            if not ok:
                raise RuntimeError(f"cannot read frame {index} of {stream}.mp4")
            frame = cv2.resize(frame, (frame.shape[1] * 270 // frame.shape[0], 270))
            cv2.putText(frame, f"{name} {index / meta['fps']:.1f}s", (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
            cells.append(frame)
        capture.release()
        rows.append(np.hstack(cells[:4]))
        rows.append(np.hstack(cells[4:]))
    width = max(r.shape[1] for r in rows)
    rows = [cv2.copyMakeBorder(r, 0, 4, 0, width - r.shape[1], cv2.BORDER_CONSTANT, value=(255, 255, 255)) for r in rows]
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out), np.vstack(rows))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("episode", help="folder written by run.py --save")
    parser.add_argument("--composer", help="panel_video.py of the make-panel-video skill: renders video, still and check")
    parser.add_argument("--out", help="video path (default EPISODE_DIR/panel.mp4)")
    parser.add_argument("--sheet", help="write a contact sheet here instead")
    args = parser.parse_args()
    folder = Path(args.episode).resolve()
    if args.sheet:
        contact_sheet(folder, args.sheet)
        print(args.sheet)
        return
    path = folder / "panel_spec.json"
    path.write_text(json.dumps(spec(folder), indent=1))
    print(path)
    if args.composer:
        out = Path(args.out).resolve() if args.out else folder / "panel.mp4"
        composer = [sys.executable, args.composer, str(path)]
        subprocess.run([*composer, "--out", str(out)], check=True)
        subprocess.run([*composer, "--check"], check=True)
        subprocess.run([*composer, "--still", "--at", "20.5", "--out", str(out.with_suffix(".png"))], check=True)


if __name__ == "__main__":
    main()
