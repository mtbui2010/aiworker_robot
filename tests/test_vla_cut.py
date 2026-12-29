"""AIWORKER_VLA_CUT: how far from the arm the guard `vla_arm` lets one goal ask; 0.1 unless set at start-up, at most 0.15."""
import pytest

from aiworker_robot import guards


def test_default_is_the_speed_limit_over_one_goal(monkeypatch):
    monkeypatch.delenv(guards.CUT_VARIABLE, raising=False)
    assert guards.goal_cut() == pytest.approx(0.1)


@pytest.mark.parametrize('value, expected', [('0.12', 0.12), ('0.15', 0.15), ('0.5', 0.15), ('0.05', 0.1),
                                             ('nan', 0.1), ('inf', 0.1), ('wide', 0.1), ('', 0.1)])
def test_setting_is_bounded(monkeypatch, value, expected):
    monkeypatch.setenv(guards.CUT_VARIABLE, value)
    assert guards.goal_cut() == pytest.approx(expected)
