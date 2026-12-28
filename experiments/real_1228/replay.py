"""Offline replay on the CPU: `replay.py MODEL` feeds logged observations before the left close to one model (one process per
model) and stores where it would close the left hand. Output: replay_<MODEL>.json"""
import json
import os
import sys

os.environ["CUDA_VISIBLE_DEVICES"] = ""  # the GPU belongs to the running training and server

sys.path.insert(0, __import__('os').path.expandvars("$WORK_ROOT/vlaserve"))
import numpy as np  # noqa: E402
import torch  # noqa: E402
import yaml  # noqa: E402
from PIL import Image  # noqa: E402

from common import OUT, closings, load, obs_at, run_dirs, tip_cm  # noqa: E402
from vlaserve.backends.base import Observation  # noqa: E402
from vlaserve.backends.lerobot_backend import LeRobotBackend  # noqa: E402

# failed grasps, hand-over failures, and four runs that went well as a control
RUNS = ["003016", "003113", "003146", "003548", "004145", "000752", "000952", "002150", "002340", "000700", "000613",
        "002023", "003509"]
BEFORE = [45, 25]  # action rows before the close (3.0 s and 1.7 s)
SEEDS = [0, 1, 2]

torch.set_num_threads(6)
name = sys.argv[1]
source = yaml.safe_load(open(os.path.expanduser("~/.config/vlaserve/models.yaml")))["models"][name]["source"]
backend = LeRobotBackend(source, device="cpu")
result = {}
for folder in run_dirs():
    run = load(folder)
    if run["run"] not in RUNS:
        continue
    start = max(closings(run, 7), key=lambda c: (c[1] or len(run["t"])) - c[0])[0]
    for before in BEFORE:
        index = obs_at(run, start - before)
        row = min(int(round(index * len(run["t"]) / run["n_obs"])), len(run["t"]) - 1)
        images = {c: np.asarray(Image.open("%s/images/%04d_%s.jpg" % (folder, index, c)).convert("RGB"))
                  for c in ("head", "wrist_l", "wrist_r")}
        for seed in SEEDS if name != "sg2-act-1223" else SEEDS[:1]:
            backend.reset()
            chunk = backend.predict(Observation(images=images, state=run["state"][row].astype(np.float32),
                                                task="bin the green bottle"), seed=seed).actions
            closed = np.nonzero(chunk[:, 7] > 0.8)[0]
            hand = tip_cm("l", chunk[int(closed[0]), 0:7]) if len(closed) else None
            key = "%s_%d" % (run["run"], before)
            result.setdefault(key, []).append(dict(close_step=int(closed[0]) if len(closed) else None,
                                                   hand=None if hand is None else hand.round(2).tolist()))
    print(run["run"], {k: v[0] for k, v in result.items() if k.startswith(run["run"])}, flush=True)
json.dump(result, open("%s/replay_%s.json" % (OUT, name), "w"))
