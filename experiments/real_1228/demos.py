"""Demo reference (train 78 + held-out 14 episodes): grasp point, height, gripper value, hand-over offset, bottle pixel."""
import json
import sys

import numpy as np

sys.path.insert(0, __import__('os').path.expandvars("$FT_ROOT/analysis"))
sys.path.insert(0, __import__('os').path.expandvars("$FT_ROOT/sg2_1223"))
import trim_plan as T  # noqa: E402
from fk_sg2 import tip_cm  # noqa: E402
from lerobot.datasets.lerobot_dataset import LeRobotDataset  # noqa: E402

from blob import green_blob  # noqa: E402
from common import OUT  # noqa: E402

DATA = __import__('os').path.expandvars("$FT_ROOT/data_1223")
mapping = json.load(open(DATA + "/mapping.json"))
rows = []
for split in ("sg2_1223_train", "sg2_1223_heldout"):
    root = DATA + "/lerobot/" + split
    states = T.load(root)
    data = LeRobotDataset("local/" + split, root=root, video_backend="pyav")
    first = {}
    for i, e in enumerate(data.hf_dataset["episode_index"]):
        first.setdefault(int(e), i)
    days = {m["new"]: m["raw"].split("/")[0] for m in mapping[split]}
    for e, (state, _) in states.items():
        left, right = state[:, 7], state[:, 15]
        grasp = int(np.nonzero((left[:-1] <= 0.53) & (left[1:] > 0.53))[0][0]) + 1
        over = grasp + int(np.nonzero((right[grasp:-1] <= 0.55) & (right[grasp + 1:] > 0.55))[0][0]) + 1
        hand = tip_cm("l", state[min(grasp + 3, len(state) - 1), :7])
        left_over = tip_cm("l", state[min(over + 3, len(state) - 1), :7])
        right_over = tip_cm("r", state[min(over + 3, len(state) - 1), 8:15])
        frame = (data[first[e]]["observation.images.head"].permute(1, 2, 0).numpy() * 255).astype(np.uint8)
        rows.append(dict(split=split, ep=e, day=days[e], hand=hand.tolist(),
                         held_left=float(np.median(left[grasp + 8:max(over, grasp + 9)])),
                         held_right=float(np.median(right[over + 8:over + 30])),
                         dz_over=float(right_over[2] - left_over[2]), blob=green_blob(frame)))
    print(split, len(states))
json.dump(rows, open(OUT + "/demos.json", "w"))
for day in ("2026-12-18", "2026-12-23"):
    part = [r for r in rows if r["day"] == day]
    for key, values in (("z at grasp cm", [r["hand"][2] for r in part]), ("left held", [r["held_left"] for r in part]),
                        ("right held", [r["held_right"] for r in part]), ("right-left z at hand-over", [r["dz_over"] for r in part])):
        print(day, len(part), key, "p5 %.2f p25 %.2f p50 %.2f p75 %.2f p95 %.2f" % tuple(np.percentile(values, [5, 25, 50, 75, 95])))
