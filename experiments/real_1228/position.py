"""Bottle place of each run from the first head frame (pixel -> robot x,y fitted on the demos' grasp points), and the grasp point
compared with it."""
import glob
import json

import numpy as np
from PIL import Image

from blob import green_blob
from common import OUT, closings, left_hand, load, run_dirs

demos = json.load(open(OUT + "/demos.json"))


def features(blob):
    """Quadratic terms of the bottle's bottom point (pixels / 1000)."""
    x, y = blob[0] / 1000.0, blob[1] / 1000.0
    return [1, x, y, x * y, x * x, y * y]


def fit(rows):
    a = np.array([features(r["blob"]) for r in rows])
    b = np.array([r["hand"][:2] for r in rows])
    return np.linalg.lstsq(a, b, rcond=None)[0]


use = [r for r in demos if r["blob"]]
for day in ("2026-12-18", "2026-12-23"):
    part = [r for r in use if r["day"] == day]
    own = [np.linalg.norm(np.array(features(r["blob"])) @ fit([s for s in part if s is not r]) - r["hand"][:2]) for r in part]
    other = fit([r for r in use if r["day"] != day])
    cross = [np.linalg.norm(np.array(features(r["blob"])) @ other - r["hand"][:2]) for r in part]
    print(day, len(part), "leave-one-out cm median %.1f p90 %.1f | fitted on the other day median %.1f"
          % (np.median(own), np.percentile(own, 90), np.median(cross)))
# the newer day has the higher hand z, as today's runs: it is used for the runs
matrix = fit([r for r in use if r["day"] == "2026-12-23"])
pooled = fit(use)
train_points = np.array([r["hand"][:2] for r in use if r["split"] == "sg2_1223_train"])

result = {}
for folder in run_dirs():
    run = load(folder)
    first = sorted(glob.glob(folder + "/images/*_head.jpg"))[0]
    blob = green_blob(np.asarray(Image.open(first).convert("RGB")))
    if blob is None:
        continue
    place = np.array(features(blob)) @ matrix  # the older day: its pixels do not map consistently
    other = np.array(features(blob)) @ pooled
    nearest = np.sort(np.linalg.norm(train_points - place, axis=1))
    entry = dict(place=place.round(1).tolist(), place_pooled=other.round(1).tolist(), nearest_demo_cm=round(float(nearest[0]), 1),
                 third_demo_cm=round(float(nearest[2]), 1), pixel=[round(blob[0]), round(blob[1])])
    left = closings(run, 7)
    if left:
        start = max(left, key=lambda c: (c[1] or len(run["t"])) - c[0])[0]
        mid = np.nonzero(run["state"][start:, 7] > 0.53)[0]
        row = min(start + (int(mid[0]) if len(mid) else 0) + 3, len(run["t"]) - 1)
        hand = left_hand(run, row)
        entry.update(grasp=hand.round(1).tolist(), off_cm=round(float(np.linalg.norm(hand[:2] - place)), 1))
    result[run["run"]] = entry
    print(run["run"], run["model"][4:18], entry["pixel"], "place", entry["place"], "grasp", entry.get("grasp"),
          "off", entry.get("off_cm"), "demo3", entry["third_demo_cm"])
json.dump(result, open(OUT + "/position.json", "w"), indent=1)
