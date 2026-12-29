"""`rate`: evenly spaced commands between two actions; off by default, one record per action."""
import time

import numpy as np
import pytest

from aiworker_robot.skills import vla_bin


class _IO:
    def __init__(self):
        self.sent = []

    def read_state(self):
        return np.zeros(len(vla_bin.NAMES))

    def send(self, action):
        self.sent.append(float(action[0]))


class _Recorder:
    def __init__(self):
        self.actions = []

    def sent(self, action):
        self.actions.append(float(action[0]))


def _run(rate, targets=(0.03, 0.06)):
    io, recorder = _IO(), _Recorder()
    run = vla_bin._Run(io, True, rate=rate)
    run.recorder = recorder
    for target in targets:
        action = np.zeros(len(vla_bin.NAMES))
        action[0] = target
        run.act(action)
    return io.sent, recorder.actions


def test_off_sends_one_command_per_action():
    sent, recorded = _run(0.0)
    assert sent == pytest.approx([0.03, 0.06])
    assert recorded == pytest.approx([0.03, 0.06])


def test_rate_fills_the_steps_between_and_records_once():
    sent, recorded = _run(50.0)  # 3 points per tick; the first action has nothing to start from
    assert sent == pytest.approx([0.03, 0.04, 0.05, 0.06])
    assert recorded == pytest.approx([0.03, 0.06])


class _SlowIO(_IO):
    """Reading and sending take time, as on the robot."""

    def read_state(self):
        time.sleep(0.005)
        return super().read_state()

    def send(self, action):
        time.sleep(0.010)
        super().send(action)


def test_rate_fits_the_work_into_one_tick():
    run = vla_bin._Run(_SlowIO(), True, rate=50.0)
    action = np.zeros(len(vla_bin.NAMES))
    run.act(action)
    started = time.monotonic()
    run.act(action)
    assert time.monotonic() - started < 1.0 / vla_bin.CONFIG['fps']  # else the loop plays the actions slower


@pytest.mark.parametrize('value', [10, 101, -1])
def test_rate_out_of_range_is_refused(value):
    with pytest.raises(vla_bin.SkillError):
        vla_bin._rate(value)


def test_rate_is_off_by_default():
    assert vla_bin._rate(None) == 0.0
