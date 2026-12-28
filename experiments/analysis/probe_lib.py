"""Helpers to probe the served pi0.5 policy with edited camera frames (analysis only, nothing is sent to the robot).

The frames and joint states come from a vla_bin run folder (steps.csv + images/NNNN_<camera>.jpg). The policy is asked
through the running vlaserve (POST /v1/act), always with the same seed, so a difference between two answers comes from
the frames and not from the flow-matching noise.
"""
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image

RUNS = Path(__import__('os').path.expandvars('$WORK_ROOT/vla_bin_runs'))
URL = 'http://127.0.0.1:11450'
MODEL = 'sg2-bin-v4'
PROMPT = 'bin the bottle'
CAMERAS = ('head', 'wrist_l', 'wrist_r')
STATE_NAMES = ['arm_l_joint%d' % i for i in range(1, 8)] + ['gripper_l_joint1'] + \
              ['arm_r_joint%d' % i for i in range(1, 8)] + ['gripper_r_joint1']


def load_run(run_name):
    """(steps dataframe, number of observations) of one run folder."""
    folder = RUNS / run_name
    df = pd.read_csv(folder / 'steps.csv')
    n_obs = len(list((folder / 'images').glob('*_head.jpg')))
    return df, n_obs


def obs_row(df, n_obs, index):
    """The steps.csv row at which observation `index` was taken (observations are evenly spread over the actions sent)."""
    return min(len(df) - 1, round(index * len(df) / n_obs))


def frames_of(run_name, index):
    """{camera: RGB uint8 array} of observation `index`."""
    folder = RUNS / run_name / 'images'
    return {cam: np.asarray(Image.open(folder / ('%04d_%s.jpg' % (index, cam))).convert('RGB')) for cam in CAMERAS}


def state_of(df, row):
    """The 16-D joint state (order of the dataset) at a steps.csv row."""
    return df[['state_' + n for n in STATE_NAMES]].iloc[row].to_numpy(dtype=np.float32)


def target_rows(df, row, count=50):
    """The policy's logged targets from `row` on, to check a reproduced chunk against."""
    return df[['target_' + n for n in STATE_NAMES]].iloc[row:row + count].to_numpy()


def make_client():
    import sys
    sys.path.insert(0, __import__('os').path.expandvars('$WORK_ROOT/vlaserve'))
    from vlaserve.client import PolicyClient
    return PolicyClient(URL, model=MODEL)


def ask(client, frames, state, seed=0):
    """The action chunk (50, 16) the policy gives for these frames and this state."""
    return client.act(frames, state=state, task=PROMPT, seed=seed).actions


def chunk_distance(a, b):
    """Mean absolute difference over the chunk: (arms rad, left gripper, right gripper)."""
    d = np.abs(np.asarray(a) - np.asarray(b))
    arms = d[:, [*range(7), *range(8, 15)]].mean()
    return float(arms), float(d[:, 7].mean()), float(d[:, 15].mean())
