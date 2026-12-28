"""Load the real runs of 2026-12-28: end.txt fields, steps.csv arrays, images, gripper events."""
import csv
import glob
import os
import re
import sys

import numpy as np

sys.path.insert(0, __import__('os').path.expandvars("$FT_ROOT/analysis"))
from fk_sg2 import tip_cm  # noqa: E402

ROOT = __import__('os').path.expandvars("$WORK_ROOT/aiworker_data/vla_runs")
OUT = __import__('os').path.expandvars("$FT_ROOT/real_1228")
CLOSE, OPEN = 0.8, 0.3  # gripper target thresholds, as the done tracker of the skill


def run_dirs():
    return sorted(glob.glob(ROOT + "/20261228_*_real"))


def load(folder):
    end = open(folder + "/end.txt").read().split("\n")[0] if os.path.exists(folder + "/end.txt") else ""

    def get(pattern, default=None):
        match = re.search(pattern, end)
        return match.group(1) if match else default

    rows = list(csv.reader(open(folder + "/steps.csv")))[1:]
    data = np.array([[float(v) if v else np.nan for v in row] for row in rows]) if rows else np.zeros((0, 49))
    images = sorted(glob.glob(folder + "/images/*_head.jpg"))
    model = get(r"model ([^;]+)", "?").strip()
    return dict(
        folder=folder, run=os.path.basename(folder)[9:15], model=model, steps=int(get(r"steps (\d+)", "0")),
        smooth=float(get(r"smooth ([\d.]+)", "0")), cancelled=end.startswith("cancelled"), end=end.split(";")[0],
        t=data[:, 0], target=data[:, 1:17], state=data[:, 17:33], sent=data[:, 33:49], n_obs=len(images))


def closings(run, index):
    """(row_closed, row_opened or None) of every closing of gripper `index` (7 left, 15 right), from the target."""
    out, start = [], None
    for row, value in enumerate(run["target"][:, index]):
        if start is None and value > CLOSE:
            start = row
        elif start is not None and value < OPEN:
            out.append((start, row))
            start = None
    if start is not None:
        out.append((start, None))
    return out


def held_value(run, index, begin, stop):
    """Median and max of the measured gripper from 0.6 s after `begin` to `stop` (rows at 15 Hz)."""
    stop = len(run["t"]) if stop is None else stop
    values = run["state"][begin + 9:max(stop, begin + 10), index]
    if not len(values):
        values = run["state"][-1:, index]
    return float(np.median(values)), float(values.max())


def obs_at(run, row):
    """The observation index nearest to action row `row` (observations come at a steady rate over the run)."""
    if not len(run["t"]):
        return 0
    return int(min(max(row, 0) * run["n_obs"] / len(run["t"]), run["n_obs"] - 1))


def left_hand(run, row, key="state"):
    return tip_cm("l", run[key][row, 0:7])


def right_hand(run, row, key="state"):
    return tip_cm("r", run[key][row, 8:15])
