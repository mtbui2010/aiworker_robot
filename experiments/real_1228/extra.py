"""Extra checks: left wrist frames after the grasp (failed against good hand-overs), where the right hand closes relative to
the left one, and how often a successful grasp leaves the gripper fully closed."""
import csv

import numpy as np
from PIL import Image, ImageDraw

from common import OUT, closings, left_hand, load, obs_at, right_hand, run_dirs

labels = {r["run"]: r for r in csv.DictReader(open(OUT + "/labels.csv"))}
runs = {r["run"]: r for r in map(load, run_dirs())}

show = ["000752", "000952", "002150", "002340", "000144", "001201", "000015", "000700", "000613", "004920", "002023", "004343"]
sheet = Image.new("RGB", (320 * 6, 180 * 2), "black")
draw = ImageDraw.Draw(sheet)
for n, name in enumerate(show):
    run = runs[name]
    start = max(closings(run, 7), key=lambda c: (c[1] or len(run["t"])) - c[0])[0]
    x, y = n % 6 * 320, n // 6 * 180
    sheet.paste(Image.open("%s/images/%04d_wrist_l.jpg" % (run["folder"], obs_at(run, start + 45))).resize((320, 180)), (x, y))
    draw.rectangle([x, y, x + 200, y + 14], fill="white")
    draw.text((x + 3, y + 2), "%s handover=%s row=%s" % (name, labels[name]["handover"], labels[name]["grip_body_top_row"]),
              fill="black")
sheet.save(OUT + "/sheets/grip_compare.jpg", quality=88)

offsets = {}
for name, label in labels.items():
    run = runs[name]
    right = closings(run, 15)
    left = closings(run, 7)
    if label["left_grasp"] != "ok" or not right or not left:
        continue
    start = max(right, key=lambda c: (c[1] or len(run["t"])) - c[0])[0]
    row = min(start + 3, len(run["t"]) - 1)
    offsets.setdefault(label["handover"], []).append((right_hand(run, row) - left_hand(run, row)).round(1))
for outcome, values in offsets.items():
    values = np.array(values)
    print(outcome, len(values), "right-left xyz median", np.median(values, 0), "z range", values[:, 2].min(), values[:, 2].max())
held = [float(r["left_gripper_held"]) for r in labels.values() if r["left_grasp"] == "ok"]
print("good left grasps with gripper > 0.9:", sum(v > 0.9 for v in held), "of", len(held))
