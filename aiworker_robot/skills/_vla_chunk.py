"""`chunk_smooth` and `seam_blend`: the policy's chunks are filtered before they are run, both off by default.

ChunkFilter sits on the two sides of vlaserve's ChunkExecutor: `wrap(client)` filters every chunk received and numbers its rows,
`take(row)` gives the target to run. Only the arm joints change. The run's own checks (speed limit, jump stop, joint limits) judge
what comes out. Chunks of a relative policy arrive from the server as absolute joints, so both kinds blend alike.
"""
import math

import numpy as np

HALF_WINDOW = 3  # actions on each side of the fit: 7 actions, 0.47 s at 15 Hz
ORDER = 2  # a parabola keeps a steady turn of the arm, where a plain average would flatten it
MAX_BLEND_S = 1.0


def smooth_chunk(actions, skip=()):
    """`actions` (H x D) with a centred Savitzky-Golay fit on every column not in `skip`: no lag.

    The window shrinks towards both ends, so the first two and the last two actions stay exactly as the policy gave them."""
    actions = np.asarray(actions, dtype=float)
    out = actions.copy()
    columns = [index for index in range(actions.shape[1]) if index not in skip]
    for row in range(len(actions)):
        half = min(HALF_WINDOW, row, len(actions) - 1 - row)
        if half <= ORDER // 2:  # as many points as the parabola has terms: it would give the action back
            continue
        offsets = np.arange(-half, half + 1)
        weights = np.linalg.pinv(np.vander(offsets, ORDER + 1, increasing=True))[0]  # the fit's value at the middle
        out[row, columns] = weights @ actions[row - half:row + half + 1][:, columns]
    return out


class ChunkFilter:
    """The chunks of one run: `smooth` filters each, `blend_s` cross-fades from the one running to the one that takes over."""

    def __init__(self, fps, smooth=False, blend_s=0.0, skip=()):
        self.smooth, self.skip = smooth, tuple(skip)
        self.blend_ticks = math.ceil(blend_s * fps) if blend_s else 0
        self._chunks = []  # every chunk received, filtered
        self._plan, self._number, self._row = None, -1, -1  # the chunk running (as it is sent) and the last row taken from it

    def wrap(self, client):
        """`client` for the ChunkExecutor: act() answers the filtered chunk with two extra columns, chunk number and row."""
        return _Filtered(client, self)

    def add(self, actions):
        actions = np.asarray(actions, dtype=float)
        chunk = smooth_chunk(actions, self.skip) if self.smooth else actions.copy()
        self._chunks.append(chunk)
        rows = np.arange(len(chunk))
        return np.column_stack([chunk, np.full(len(chunk), len(self._chunks) - 1), rows])

    def take(self, tagged):
        """The target of one row the executor gives: the two extra columns are removed."""
        number, row = int(tagged[-2]), int(tagged[-1])
        if number != self._number:
            self._plan = self._take_over(self._chunks[number], row)
            self._number = number
        self._row = row
        return self._plan[row].copy()

    def planned(self, rows):
        """The targets the queued rows will give, filtered and blended as far as known: the prefix of RTC."""
        out = []
        for tagged in rows:
            number, row = int(tagged[-2]), int(tagged[-1])
            # a chunk not taken from yet is not blended yet
            chunk = self._plan if number == self._number else self._chunks[number]
            out.append(chunk[row])
        return np.stack(out)

    def _take_over(self, chunk, first):
        """The new plan from its row `first` on. The executor drops the rows whose time has passed, so row `first` is for the same
        tick as the row after the last one taken of the old plan: the two are mixed tick by tick, the new one rising."""
        plan = chunk.copy()
        if self._plan is None or not self.blend_ticks:
            return plan
        columns = [index for index in range(plan.shape[1]) if index not in self.skip]
        for tick in range(self.blend_ticks):
            old, new = self._row + 1 + tick, first + tick
            if old >= len(self._plan) or new >= len(plan):
                break
            share = (tick + 1) / (self.blend_ticks + 1)  # of the new chunk
            plan[new, columns] = (1 - share) * self._plan[old, columns] + share * plan[new, columns]
        return plan


class _Filtered:
    def __init__(self, client, chunks):
        self._client, self._chunks = client, chunks

    def act(self, **observation):
        chunk = self._client.act(**observation)
        chunk.actions = self._chunks.add(chunk.actions)
        return chunk
