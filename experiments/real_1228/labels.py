"""labels.csv (hand-made labels from the contact sheets, plus measures) and the numbers of the report."""
import csv
import json

import numpy as np

from common import OUT, closings, left_hand, load, run_dirs, tip_cm

OK = ("ok", "ok", "yes", "")
# run: (left grasp, hand-over, bin, note); every run not listed here is OK. 001929 was not armed (0 actions) and is left out.
NOT_OK = {
    "000144": ("ok", "unclear", "unclear", "operator took the tilted bottle from the right hand"),
    "000752": ("ok", "fail", "no", "bottle fell as the left hand let go"),
    "000952": ("ok", "fail", "no", "bottle fell as the left hand let go"),
    "001201": ("ok", "fail", "no", "right hand stopped beside the bottle, never closed"),
    "002150": ("ok", "fail", "no", "bottle fell as the left hand let go"),
    "002227": ("ok", "fail", "no", "bottle swung to horizontal in the left hand, stalled"),
    "002340": ("ok", "unclear", "unclear", "operator took the bottle at the hand-over"),
    "003016": ("fail", "na", "no", "missed: closed beside the bottle"),
    "003113": ("fail", "na", "no", "closed and opened without lifting"),
    "003146": ("fail", "na", "no", "missed repeatedly: closed beside the bottle"),
    "003548": ("fail", "na", "no", "bottle knocked over"),
    "004145": ("fail", "na", "no", "bottle knocked over"),
    "004343": ("ok", "ok", "no", "held near horizontal by the right hand, released outside the bin"),
}


def wilson(k, n, z=1.96):
    if not n:
        return "-"
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return "%d/%d (%.0f-%.0f%%)" % (k, n, 100 * max(centre - half, 0), 100 * min(centre + half, 1))


def execution(run, row):
    """Following error (cm) at `row`, lag (s) over the 4 s before it, and the largest target-sent difference (rad) there."""
    begin = max(row - 60, 0)
    goal = tip_cm("l", run["target"][begin:row + 1, 0:7])
    got = tip_cm("l", run["state"][begin:row + 1, 0:7])
    errors = [np.mean(np.linalg.norm(got[k:] - goal[:len(goal) - k], axis=1)) for k in range(0, 13)]
    clip = np.nanmax(np.abs(run["target"][begin:row + 1] - run["sent"][begin:row + 1])[:, :7])
    return float(np.linalg.norm(got[-1] - goal[-1])), int(np.argmin(errors)) / 15.0, float(clip)


position = json.load(open(OUT + "/position.json"))
grip = json.load(open(OUT + "/grip_runs.json"))
rows = []
for folder in run_dirs():
    run = load(folder)
    name = run["run"]
    if name == "001929":
        continue
    grasp, over, inbin, note = NOT_OK.get(name, OK)
    full = "unclear" if inbin == "unclear" else "yes" if (grasp, over, inbin) == ("ok", "ok", "yes") else "no"
    model = "mix" if "+" in run["model"] else run["model"].replace("sg2-", "")
    left = closings(run, 7)
    entry = dict(run=name, model=model, steps=run["steps"], smooth=run["smooth"], cancelled=int(run["cancelled"]),
                 left_grasp=grasp, handover=over, in_bin=inbin, full=full, note=note, grip_body_top_row=grip.get(name))
    if left:
        start = max(left, key=lambda c: (c[1] or len(run["t"])) - c[0])[0]
        held = run["state"][start + 9:start + 40, 7]
        err, lag, clip = execution(run, start)
        entry.update(left_z_cm=round(float(left_hand(run, min(start + 3, len(run["t"]) - 1))[2]), 1),
                     left_gripper_held=round(float(np.median(held)), 2), follow_err_cm=round(err, 1), lag_s=round(lag, 2),
                     target_minus_sent_rad=round(clip, 3))
    where = position.get(name, {})
    if where:
        entry.update(bottle_x_cm=where["place"][0], bottle_y_cm=where["place"][1], grasp_off_cm=where.get("off_cm"),
                     third_demo_cm=where["third_demo_cm"], left_strip=int(where["place"][1] > 42.4))
    rows.append(entry)

keys = list(dict.fromkeys(k for r in rows for k in r))
with open(OUT + "/labels.csv", "w", newline="") as handle:
    writer = csv.DictWriter(handle, keys)
    writer.writeheader()
    writer.writerows(rows)


def table(name, part):
    def rate(key, good):
        clear = [r for r in part if r[key] not in ("unclear", "na")]
        return wilson(sum(r[key] == good for r in clear), len(clear))

    offs = [r["grasp_off_cm"] for r in part if r.get("grasp_off_cm") is not None and r["left_grasp"] == "ok"]
    print("%-18s n=%2d cancelled=%d grasp %s | hand-over %s | full %s | off med %.1f | strip %d, far(>6cm) %d" % (
        name, len(part), sum(r["cancelled"] for r in part), rate("left_grasp", "ok"), rate("handover", "ok"),
        rate("full", "yes"), np.median(offs) if offs else np.nan, sum(r.get("left_strip", 0) for r in part),
        sum(r.get("third_demo_cm", 0) > 6 for r in part)))


for model in dict.fromkeys(r["model"] for r in rows):
    table(model, [r for r in rows if r["model"] == model])
table("SmolVLA all", [r for r in rows if r["model"] != "act-1223"])
table("abs SmolVLA", [r for r in rows if r["model"] in ("top01-base", "top04-lora", "top05-lora-sim", "top08-sim1000")])
table("rel (incl strip)", [r for r in rows if r["model"] in ("top02-rel", "top09-strip-rel")])
table("ALL", rows)
table("strip places", [r for r in rows if r.get("left_strip")])
table("not strip", [r for r in rows if not r.get("left_strip")])

print("\nhand-over outcome against grip (rows with a lifted bottle)")
for outcome in ("ok", "fail", "unclear"):
    part = [r for r in rows if r["left_grasp"] == "ok" and r["handover"] == outcome]
    for key in ("grip_body_top_row", "left_z_cm"):
        values = [r[key] for r in part if r.get(key) is not None]
        print(outcome, key, len(values), "median", np.median(values), "range", min(values), max(values))
clear = [r for r in rows if r["left_grasp"] == "ok" and r["handover"] in ("ok", "fail") and r.get("grip_body_top_row")]
for low, high in ((0, 118), (118, 126), (126, 135), (135, 999)):
    part = [r for r in clear if low <= r["grip_body_top_row"] < high]
    print("body top row %d-%d: hand-over fail %d/%d" % (low, high, sum(r["handover"] == "fail" for r in part), len(part)))
z = [r for r in clear]
print("corr z-row in runs", np.corrcoef([r["left_z_cm"] for r in z], [r["grip_body_top_row"] for r in z])[0, 1])
for r in rows:
    if r["handover"] in ("fail", "unclear") or r["left_grasp"] == "fail" or r["in_bin"] == "no":
        print(r["run"], r["model"], {k: r.get(k) for k in ("left_z_cm", "grip_body_top_row", "left_gripper_held", "grasp_off_cm",
                                                       "follow_err_cm", "lag_s", "target_minus_sent_rad", "bottle_y_cm")})
for key in ("follow_err_cm", "lag_s", "target_minus_sent_rad"):
    for group, part in (("success", [r for r in rows if r["full"] == "yes"]), ("fail", [r for r in rows if r["full"] == "no"])):
        values = [r[key] for r in part if r.get(key) is not None]
        print(key, group, "median %.3f max %.3f" % (np.median(values), max(values)))
demos = json.load(open(OUT + "/demos.json"))
for day in ("2026-12-18", "2026-12-23"):
    top = [r["top"] for r in demos if r["day"] == day and r["top"]]
    print(day, "demo share below row 118:", round(float(np.mean(np.array(top) < 118)), 3), len(top))
