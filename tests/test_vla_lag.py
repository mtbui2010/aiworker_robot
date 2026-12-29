"""lag_ok: an arm that trails a smoothly moving target is not stopped; a jump, or an arm that does not move, still is."""
import numpy as np
import pytest

from aiworker_robot.skills import vla_bin

WRIST = 14


class _IO:
    def __init__(self, follow):
        self.state, self.follow, self.sent = np.zeros(len(vla_bin.NAMES)), follow, []

    def read_state(self):
        return self.state.copy()

    def send(self, action):
        self.sent.append(float(action[WRIST]))
        self.state[WRIST] += min(self.follow, max(float(action[WRIST]) - self.state[WRIST], 0.0))


def _drive(follow, lag_ok, targets):
    run = vla_bin._Run(_IO(follow), True, lead=0.15, lag_ok=lag_ok)
    for value in targets:
        action = np.zeros(len(vla_bin.NAMES))
        action[WRIST] = value
        run.act(action)
    return run


RAMP = [0.035 * tick for tick in range(1, 41)]  # 0.5 rad/s up to 1.4 rad; the arm below does 0.25 rad/s


def test_off_stops_an_arm_that_trails():
    with pytest.raises(vla_bin.JumpTooBig):
        _drive(0.017, False, RAMP)


def test_on_lets_a_moving_arm_catch_up():
    run = _drive(0.017, True, RAMP)
    assert run.sent == len(RAMP) and run.waited > 0
    assert max(np.diff(run.io.sent)) <= vla_bin.CONFIG['arm_speed_limit'] / vla_bin.CONFIG['fps'] + 1e-6


def test_on_still_stops_an_arm_that_does_not_move():
    with pytest.raises(vla_bin.JumpTooBig):
        _drive(0.0, True, RAMP)


def test_on_still_stops_a_jump():
    with pytest.raises(vla_bin.JumpTooBig):
        _drive(0.017, True, RAMP[:25] + [1.55])


def test_on_still_stops_far_beyond():
    with pytest.raises(vla_bin.JumpTooBig):
        _drive(0.017, True, [0.035 * tick for tick in range(1, 80)])
