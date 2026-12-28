"""Print the gripper events of every run (rows at 15 Hz) with the measured gripper value and the hand positions."""
import json

import numpy as np

from common import OUT, closings, held_value, left_hand, load, right_hand, run_dirs

result = []
for folder in run_dirs():
    run = load(folder)
    info = {k: run[k] for k in ("run", "model", "steps", "smooth", "cancelled", "n_obs")}
    info["rows"] = len(run["t"])
    for name, index, hand in (("left", 7, left_hand), ("right", 15, right_hand)):
        info[name] = []
        for start, stop in closings(run, index):
            median, peak = held_value(run, index, start, stop)
            pos = hand(run, start)
            info[name].append(dict(row=start, open=stop, held=round(median, 2), peak=round(peak, 2),
                                   pos=np.round(pos, 1).tolist()))
    result.append(info)
    fmt = lambda events: " ".join("%d-%s(%.2f/%.2f z%.1f)" % (e["row"], e["open"], e["held"], e["peak"], e["pos"][2])
                                  for e in events)
    print(info["run"], info["model"][4:22], info["rows"], "C" if info["cancelled"] else " ", "L", fmt(info["left"]),
          "| R", fmt(info["right"]))
json.dump(result, open(OUT + "/events.json", "w"), indent=1)
