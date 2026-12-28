"""Where each replayed model would close the left hand, against the place of the bottle and against the run itself."""
import json

import numpy as np

from common import OUT

MODELS = ["sg2-top01-base", "sg2-top02-rel", "sg2-top04-lora", "sg2-act-1223"]
position = json.load(open(OUT + "/position.json"))
data = {m: json.load(open("%s/replay_%s.json" % (OUT, m))) for m in MODELS}
summary = {m: [] for m in MODELS}
for key in data[MODELS[0]]:
    run = key.split("_")[0]
    place = np.array(position[run]["place"])
    line = "%s run z %.1f off %.1f |" % (key, position[run]["grasp"][2], position[run]["off_cm"])
    for model in MODELS:
        hands = [e["hand"] for e in data[model].get(key, []) if e["hand"]]
        total = len(data[model].get(key, []))
        if hands:
            mean = np.mean(hands, axis=0)
            off = float(np.linalg.norm(mean[:2] - place))
            summary[model].append((key, off, float(mean[2])))
            line += " %s off %.1f z %.1f (%d/%d) |" % (model[4:9], off, mean[2], len(hands), total)
        else:
            line += " %s no close |" % model[4:9]
    print(line)
common = set.intersection(*[{k for k, _, _ in v} for v in summary.values()])
for model, values in summary.items():
    part = [(o, z) for k, o, z in values if k in common]
    print(model, "cases", len(values), "same cases", len(part), "off median %.1f z median %.1f"
          % (np.median([o for o, _ in part]), np.median([z for _, z in part])))
