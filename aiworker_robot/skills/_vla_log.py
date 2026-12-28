"""A log of one `vla_bin` run, to see afterwards why it went badly.

Set the environment variable VLA_BIN_LOG_DIR and every run writes its own folder there:
  steps.csv   one row per action: time, the policy's target, the measured state, what was sent (empty when nothing was sent)
  images/     the three frames of every observation, as JPEG, named <observation>_<camera>.jpg (RGB as the policy saw them)
"""
import csv
import os
import time
from datetime import datetime
from pathlib import Path

import numpy as np
from robot_body import data_dirs

from ._vla_io import SIDE_JOINTS

NAMES = SIDE_JOINTS['left'] + SIDE_JOINTS['right']  # the 16 joints in the order of the dataset's state and action

ENV_DIR = 'VLA_BIN_LOG_DIR'
JPEG_QUALITY = 90


class RunLog:
    """The folder of one run: open it, call observed() and acted() as the run goes, close() at the end."""

    def __init__(self, folder):
        self.folder = Path(folder)
        (self.folder / 'images').mkdir(parents=True, exist_ok=True)
        self._file = open(self.folder / 'steps.csv', 'w', newline='')
        self._writer = csv.writer(self._file)
        self._writer.writerow(['t_s'] + ['%s_%s' % (kind, name) for kind in ('target', 'state', 'sent') for name in NAMES])
        self._start = time.monotonic()
        self._observations = 0

    def observed(self, images, state):
        """Save the frames of an observation (the state is logged with each action, not here)."""
        if images:
            import cv2  # noqa: PLC0415  (the robot's venv has it)
            for camera, frame in images.items():
                path = self.folder / 'images' / ('%04d_%s.jpg' % (self._observations, camera))
                cv2.imwrite(str(path), cv2.cvtColor(np.asarray(frame), cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
        self._observations += 1

    def acted(self, target, state, sent):
        """One row: the policy's `target`, the measured `state`, what was `sent` (None = not sent)."""
        row = [round(time.monotonic() - self._start, 3)]
        for values in (target, state, sent):
            row += [''] * len(NAMES) if values is None else [float(v) for v in values]
        self._writer.writerow(row)
        self._file.flush()  # a run that is cut short still leaves its rows

    def chunk(self, t_s, number, phase, model):
        """One row of chunks.csv (vla_bin_mix): which model chunk `number` was asked from, in which phase."""
        path = self.folder / 'chunks.csv'
        new = not path.exists()
        with open(path, 'a', newline='') as handle:  # opened per row: a late request after close() still writes
            writer = csv.writer(handle)
            if new:
                writer.writerow(['t_s', 'chunk', 'phase', 'model'])
            writer.writerow([round(t_s, 3), number, phase, model])

    def end(self, reason):
        """Why the run ended (done, time limit, stop, error), in end.txt."""
        try:
            (self.folder / 'end.txt').write_text('%s\n' % reason)
        except OSError:
            pass  # the log must not replace the error that ended the run

    def close(self):
        self._file.close()


def from_environment(mode):
    """A RunLog in a new folder under $VLA_BIN_LOG_DIR (named by the time and `mode`), or None when the variable is not set."""
    base = os.environ.get(ENV_DIR)
    if not base:
        return None
    folder = Path(base) / ('%s_%s' % (datetime.now().strftime('%Y%m%d_%H%M%S_%f'), mode))
    return RunLog(folder)


# the folder `log=True` writes to when VLA_BIN_LOG_DIR is not set: <parent of the repo>/aiworker_data/vla_runs (robot_body data_dirs)
DEFAULT_DIR = data_dirs.vla_runs(Path(__file__).resolve().parents[2], 'aiworker')


class LogError(RuntimeError):
    """The log folder could not be made or written."""


def parse_choice(value):
    """The `log` argument: None (not given), True / False (also as the words true, yes, 1, false, no, 0), or a folder path as text."""
    if value is None or isinstance(value, bool):
        return value
    text = str(value).strip()
    if text.lower() in ('true', 'yes', '1'):
        return True
    if text.lower() in ('false', 'no', '0', ''):
        return False
    return text


def open_log(choice, mode):
    """The RunLog the `log` argument asks for, or None. None: the environment variable decides (off when unset); False: off;
    True: a new folder under $VLA_BIN_LOG_DIR or DEFAULT_DIR; a path: a new folder under it. LogError when it cannot be written."""
    if choice is None:
        return from_environment(mode)
    if choice is False:
        return None
    base = os.environ.get(ENV_DIR) or str(DEFAULT_DIR) if choice is True else str(choice)
    folder = Path(base) / ('%s_%s' % (datetime.now().strftime('%Y%m%d_%H%M%S_%f'), mode))
    try:
        return RunLog(folder)
    except OSError as exc:
        raise LogError('the log folder %s cannot be written (%s): give a writable one, log=/another/folder, '
                       'or leave log off' % (base, exc)) from exc
