"""`lead`: the speed limit steps from the last command, never more than `lead` ahead of the arm; off by default."""
import numpy as np
import pytest

from aiworker_robot.skills import vla_bin

FPS = 15
STEP = 1.0 / FPS
ARM = 0


def _zeros():
    return np.zeros(len(vla_bin.NAMES))


def _trailing_arm(lead, ticks=30, follow=0.2):
    """An arm that covers `follow` of the way to its command each tick, asked for 0.5 rad on one joint."""
    current, command, target = _zeros(), None, _zeros()
    target[ARM] = 0.5
    for _ in range(ticks):
        command = vla_bin.limit_action(target, current, FPS, command, lead)
        assert command[ARM] - current[ARM] <= max(lead, STEP) + 1e-6
        current = current + follow * (command - current)
    return current[ARM]


def test_lead_off_is_the_old_limit():
    target = _zeros()
    target[ARM] = 0.5
    sent = vla_bin.limit_action(target, _zeros(), FPS, np.full(len(vla_bin.NAMES), 0.3))
    assert sent[ARM] == pytest.approx(STEP)


def test_lead_lets_a_trailing_arm_reach_the_target_sooner():
    assert _trailing_arm(0.25, ticks=10) > 1.8 * _trailing_arm(0.0, ticks=10)


def test_command_never_steps_faster_than_the_speed_limit():
    target, command = _zeros(), None
    target[ARM] = 0.5
    for _ in range(3):
        previous = 0.0 if command is None else command[ARM]
        command = vla_bin.limit_action(target, _zeros(), FPS, command, 0.25)
        assert command[ARM] - previous <= STEP + 1e-6


def test_jump_stop_is_unchanged():
    target = _zeros()
    target[ARM] = 0.61
    with pytest.raises(vla_bin.JumpTooBig):
        vla_bin.limit_action(target, _zeros(), FPS, _zeros(), 0.25)


@pytest.mark.parametrize('value', [-0.1, 0.41])
def test_lead_out_of_range_is_refused(value):
    with pytest.raises(vla_bin.SkillError):
        vla_bin._lead(value)


def test_lead_is_off_by_default():
    assert vla_bin._lead(None) == 0.0
