"""rel_speed: the relative policy's chunks are played faster on the same path; off by default."""
import numpy as np
import pytest

from aiworker_robot.skills import vla_bin_mix


def test_off_keeps_the_chunk():
    chunk = np.arange(12.0).reshape(6, 2)
    assert np.array_equal(vla_bin_mix.retime(chunk, 1.0), chunk)


def test_faster_keeps_both_ends_in_fewer_ticks():
    chunk = np.arange(14.0).reshape(14, 1)
    fast = vla_bin_mix.retime(chunk, 1.3)[:, 0]
    assert len(fast) == 11
    assert fast[0] == 0 and fast[-1] == 13
    assert np.diff(fast) == pytest.approx(np.full(10, 1.3))


@pytest.mark.parametrize('value', [0.5, 0, 2.1])
def test_out_of_range_is_refused(value):
    with pytest.raises(vla_bin_mix.SkillError):
        vla_bin_mix._rel_speed(value)


def test_default_is_off():
    assert vla_bin_mix._rel_speed(None) == 1.0
