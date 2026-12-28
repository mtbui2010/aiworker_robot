"""Where on the bottle is it gripped? In the left wrist frame 2-3 s after the grasp the bottle is rigid with the camera, so the
row of the top of its green body tells the grip height: a LOW row number (cap high in the image) = gripped low on the bottle.
Measured on the demos and on the runs, both scaled to 320x180. Lift height does not enter this measure."""
import json
import sys

import numpy as np
from PIL import Image
from scipy import ndimage

sys.path.insert(0, __import__('os').path.expandvars("$FT_ROOT/analysis"))
sys.path.insert(0, __import__('os').path.expandvars("$FT_ROOT/sg2_1223"))
import trim_plan as T  # noqa: E402
from lerobot.datasets.lerobot_dataset import LeRobotDataset  # noqa: E402

from common import OUT, closings, load, obs_at, run_dirs  # noqa: E402


def body_top(image):
    """Top row of the green body of the held bottle in a 320x180 left wrist image, or None."""
    img = np.asarray(image.convert("RGB").resize((320, 180))).astype(int)
    r, g, b = img[..., 0], img[..., 1], img[..., 2]
    mask = (g > r + 18) & (g > b - 8) & (g > 35)
    labels, count = ndimage.label(ndimage.binary_opening(mask))
    if not count:
        return None
    sizes = ndimage.sum(mask, labels, range(1, count + 1))
    ys, xs = np.nonzero(labels == int(np.argmax(sizes)) + 1)
    if len(ys) < 600 or not 80 < xs.mean() < 240:
        return None
    return float(np.percentile(ys, 3))


demos = json.load(open(OUT + "/demos.json"))
for split in ("sg2_1223_train", "sg2_1223_heldout"):
    root = __import__('os').path.expandvars("$FT_ROOT/data_1223/lerobot/") + split
    states = T.load(root)
    data = LeRobotDataset("local/" + split, root=root, video_backend="pyav")
    first = {}
    for i, e in enumerate(data.hf_dataset["episode_index"]):
        first.setdefault(int(e), i)
    for row in (r for r in demos if r["split"] == split):
        state = states[row["ep"]][0]
        left = state[:, 7]
        grasp = int(np.nonzero((left[:-1] <= 0.53) & (left[1:] > 0.53))[0][0]) + 1
        frame = data[first[row["ep"]] + min(grasp + 40, len(state) - 1)]["observation.images.wrist_l"]
        frame = (frame.permute(1, 2, 0).numpy() * 255).astype(np.uint8)
        row["top"] = body_top(Image.fromarray(frame))
json.dump(demos, open(OUT + "/demos.json", "w"))

runs = {}
for folder in run_dirs():
    run = load(folder)
    left = closings(run, 7)
    if not left:
        continue
    start = max(left, key=lambda c: (c[1] or len(run["t"])) - c[0])[0]
    index = obs_at(run, start + 45)
    runs[run["run"]] = body_top(Image.open("%s/images/%04d_wrist_l.jpg" % (folder, index)))
json.dump(runs, open(OUT + "/grip_runs.json", "w"), indent=1)

for day in ("2026-12-18", "2026-12-23"):
    part = [r for r in demos if r["day"] == day and r["top"] is not None]
    top = np.array([r["top"] for r in part])
    z = np.array([r["hand"][2] for r in part])
    print(day, len(part), "body top row p5 %.0f p50 %.0f p95 %.0f" % tuple(np.percentile(top, [5, 50, 95])),
          "corr(z, top) %.2f slope %.1f rows/cm" % (np.corrcoef(z, top)[0, 1], np.polyfit(z, top, 1)[0]),
          "held>0.9: top %.0f vs %.0f" % (np.median([r["top"] for r in part if r["held_left"] > 0.9] or [0]),
                                        np.median([r["top"] for r in part if r["held_left"] <= 0.9] or [0])))
print({k: (round(v) if v is not None else None) for k, v in runs.items()})
