"""When is a `vla_bin` run done? From the actions sent: a gripper closed and opened again, then both arms stood still.

All 40 training episodes of sg2_bin_v3 have that gripper cycle, and they end within 2.5 s of the last arm movement (median 0.4 s),
so the stillness asked for is short (kcare's 5-7 s would never be seen at the end of a demonstration).
"""
import numpy as np

GRIPPERS = (7, 15)  # indices of the two grippers in the 16-D action


class DoneTracker:
    """Push every action sent; push() returns the reason the run is done, or '' while it is not."""

    def __init__(self, fps, min_seconds=10.0, still_seconds=2.0, tol=0.05, close_above=0.8, open_below=0.3):
        self.fps = float(fps)
        self.min_ticks = int(min_seconds * self.fps)  # nothing is judged before this: the start is also still
        self.still_ticks = max(int(still_seconds * self.fps), 2)
        self.tol, self.close_above, self.open_below = tol, close_above, open_below
        self.still_seconds = still_seconds
        self.closed = set()  # grippers seen closed
        self.cycled = None  # the gripper that closed and then opened
        self.recent = []  # the arm part of the last still_ticks actions
        self.ticks = 0

    def push(self, action):
        action = np.asarray(action, dtype=float)
        self.ticks += 1
        for index in GRIPPERS:
            if action[index] > self.close_above:
                self.closed.add(index)
            elif index in self.closed and action[index] < self.open_below and self.cycled is None:
                self.cycled = index
        self.recent = (self.recent + [np.delete(action, GRIPPERS)])[-self.still_ticks:]
        if self.cycled is None or self.ticks < self.min_ticks or len(self.recent) < self.still_ticks:
            return ''
        if float(np.ptp(np.array(self.recent), axis=0).max()) > self.tol:
            return ''
        side = 'left' if self.cycled == GRIPPERS[0] else 'right'
        return 'the %s gripper closed and opened again, and the arms stood still for %g s' % (side, self.still_seconds)
