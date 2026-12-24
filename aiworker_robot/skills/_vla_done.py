"""When is a `vla_bin` run done? From the actions sent: every gripper that closed has opened again, then both arms stood still.
The stillness is counted only while the right gripper (the one that drops the bottle) is open.

All 40 training episodes of sg2_bin_v3 have that gripper cycle, and they end within 2.5 s of the last arm movement (median 0.4 s),
so the stillness asked for is short (kcare's 5-7 s would never be seen at the end of a demonstration).
"""
import numpy as np

GRIPPERS = (7, 15)  # indices of the two grippers in the 16-D action


class DoneTracker:
    """Push every action sent; push() returns the reason the run is done, or '' while it is not."""

    def __init__(self, fps, min_seconds=10.0, still_seconds=2.0, tol=0.10, close_above=0.8, open_below=0.3, release_seconds=None,
                 hold_seconds=0.5):
        self.fps = float(fps)
        # release rule: the right gripper held (closed for hold_seconds) after the left one let go, then opened again = the bottle was dropped;
        # the run is done release_seconds later, whatever the arms do (None = the rule is off)
        self.release_ticks = None if release_seconds is None else max(int(release_seconds * self.fps), 1)
        self.hold_ticks = max(int(hold_seconds * self.fps), 1)  # a short spike of the target above close_above is not a closing
        self.left_let_go, self.right_ticks_closed, self.right_holding, self.released_tick = False, 0, False, None
        self.min_ticks = int(min_seconds * self.fps)  # nothing is judged before this: the start is also still
        self.still_ticks = max(int(still_seconds * self.fps), 2)
        self.tol, self.close_above, self.open_below = tol, close_above, open_below
        self.still_seconds = still_seconds
        self.holding = set()  # grippers closed and not opened again
        self.cycled = None  # the last gripper that closed and then opened
        self.recent = []  # the arm part of the last still_ticks actions
        self.ticks = 0

    def push(self, action):
        action = np.asarray(action, dtype=float)
        self.ticks += 1
        for index in GRIPPERS:
            if action[index] > self.close_above:
                self.holding.add(index)
            elif index in self.holding and action[index] < self.open_below:
                self.holding.discard(index)
                self.cycled = index
        released = self._release(action)
        if released:
            return released
        self.recent = (self.recent + [np.delete(action, GRIPPERS)])[-self.still_ticks:]
        # stillness counts only while the right hand is open: ending mid-opening would let hold() freeze it on the bottle
        if action[GRIPPERS[1]] >= self.open_below:
            self.recent = []
        # after a handover one hand has let go while the other still holds: not done yet
        if self.cycled is None or self.holding or self.ticks < self.min_ticks or len(self.recent) < self.still_ticks:
            return ''
        if float(np.ptp(np.array(self.recent), axis=0).max()) > self.tol:
            return ''
        side = 'left' if self.cycled == GRIPPERS[0] else 'right'
        return 'the %s gripper closed and opened again, and the arms stood still for %g s' % (side, self.still_seconds)


    def _release(self, action):
        """The reason the run is done because the right gripper dropped the bottle, or ''. Left, then right: the left gripper closed and
        opened (it let go), the right one held for hold_seconds and opened again; the run ends release_ticks after that opening."""
        if self.release_ticks is None:
            return ''
        left, right = GRIPPERS
        if self.cycled == left:
            self.left_let_go = True
        self.right_ticks_closed = self.right_ticks_closed + 1 if action[right] > self.close_above else 0
        if self.right_ticks_closed >= self.hold_ticks:
            self.right_holding = True
        elif self.right_holding and action[right] < self.open_below:
            self.right_holding = False  # this closing is over
            if self.left_let_go and self.released_tick is None:
                self.released_tick = self.ticks  # the left one had let go before: the bottle is dropped
        if self.released_tick is not None and self.ticks - self.released_tick >= self.release_ticks and self.ticks >= self.min_ticks:
            return 'the right gripper dropped the bottle (it closed after the left one let go, then opened), %g s ago' % (
                self.release_ticks / self.fps)
        return ''


class GraspCheck:
    """Push the target and the measured state of every tick; push() returns why a grasp was missed, or ''.

    A gripper holding the bottle stops near 0.72 rad; on nothing it follows its target past 0.95. Closing fully after a firm hold
    is the other hand taking the bottle (handover), so only a closing that never held firmly counts as a miss.
    """

    def __init__(self, fps, held=(0.3, 0.78), held_seconds=2.0, held_tol=0.03, empty_above=0.95, empty_seconds=0.5):
        self.held, self.held_tol, self.empty_above = held, held_tol, empty_above
        self.held_ticks = int(held_seconds * fps)
        self.empty_ticks = max(int(empty_seconds * fps), 1)
        self.recent = {index: [] for index in GRIPPERS}  # measured values of this closing
        self.firm = dict.fromkeys(GRIPPERS, False)
        self.empty = dict.fromkeys(GRIPPERS, 0)

    def push(self, target, state):
        for index in GRIPPERS:
            if target[index] <= 0.8:  # not asked to hold: the next closing is judged anew
                self.recent[index], self.firm[index], self.empty[index] = [], False, 0
                continue
            measured = float(state[index])
            window = self.recent[index] = (self.recent[index] + [measured])[-self.held_ticks:]
            if (len(window) == self.held_ticks and self.held[0] <= min(window) and max(window) <= self.held[1]
                    and max(window) - min(window) <= self.held_tol):
                self.firm[index] = True
            self.empty[index] = self.empty[index] + 1 if measured > self.empty_above and not self.firm[index] else 0
            if self.empty[index] >= self.empty_ticks:
                return 'the %s gripper closed on nothing' % ('left' if index == GRIPPERS[0] else 'right')
        return ''
