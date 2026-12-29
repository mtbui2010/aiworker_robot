"""rel_speed changes the chunks of the relative model only."""
import numpy as np

from aiworker_robot.skills import vla_bin_mix


class _Chunk:
    def __init__(self):
        self.actions = np.zeros((14, 16))


class _Client:
    def act(self, **request):
        return _Chunk()


def test_only_the_relative_models_chunks_are_played_faster():
    state = np.zeros(16)
    for phases, length in ((('start',), 11), ((), 14)):
        client = vla_bin_mix.PhaseClient(_Client(), 'absolute', 'relative', phases, 1.3)
        assert len(client.act(images={}, state=state).actions) == length
