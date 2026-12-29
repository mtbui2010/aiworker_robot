"""rel_speed changes the chunks of the relative model only, and keeps them long enough for the refill point."""
import numpy as np
import pytest

from aiworker_robot.skills import vla_bin_mix


class _Chunk:
    def __init__(self):
        self.actions = np.zeros((14, 16))


class _Client:
    def act(self, **request):
        return _Chunk()


def test_only_the_relative_models_chunks_are_played_faster():
    state = np.zeros(16)
    for phases, length in ((('start',), 13), ((), 14)):
        client = vla_bin_mix.PhaseClient(_Client(), 'absolute', 'relative', phases, 1.3)
        assert len(client.act(images={}, state=state).actions) == length


def test_the_next_chunk_is_asked_after_the_same_path():
    chunk = np.arange(50.0).reshape(50, 1)
    for speed in (1.3, 1.5, 2.0):
        fast = vla_bin_mix.faster_chunk(chunk, speed)[:, 0]
        ticks = len(fast) - 25  # until half of the run actions are left
        assert fast[ticks] == pytest.approx(25, abs=speed)
        assert fast[-1] == 49
