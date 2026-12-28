"""`hold_right`: the right arm waits high until the left gripper has grasped, then joins the policy again.

It only replaces the right arm targets; the speed limit, the jump stop (of every target it gives) and the joint limits of the
run stay. After the grasp the policy may ask for a pose farther than the jump stop allows: the arm is then led there one tick of
the speed limit at a time, only for REJOIN_S and only up to REJOIN_MAX_RAD; anything beyond is passed on and stops the run.
"""
import numpy as np

# right arm joints (rad): the median pose of the right arm as the left gripper closed, over the accepted episodes of 2026-12-23
# and 2026-12-28; its hand is about 13 cm above the left grasp height, and the straight way there from ready_back only goes up
POSE = (0.033, -0.134, 0.351, -1.977, 0.210, 0.238, -0.291)
ARM, GRIP = slice(8, 15), 15  # the right arm and gripper in the 16-D action
LEFT_GRIP = 7
LEFT_CLOSED = 0.5338  # rad, measured: the threshold of _vla_phase
GRASP_S = 0.5  # closed this long: it has grasped
REJOIN_S = 3.0  # the longest way back to the policy
REJOIN_MAX_RAD = 1.2  # farther than this the run stops as it would without the hold


class RightHold:
    """apply(target, state) once per tick returns the target to use."""

    def __init__(self, fps, arm_speed, max_jump):
        self.step = arm_speed / fps  # rad per tick
        self.max_jump = max_jump
        self.grasp_ticks = max(int(GRASP_S * fps), 1)
        self.rejoin_ticks = int(REJOIN_S * fps)
        self.closed = 0
        self.gripper = None  # the right gripper as the run started
        self.stage = 'hold'  # hold -> rejoin -> off

    def apply(self, target, state):
        state = np.asarray(state, dtype=float)
        if self.stage == 'hold':
            self.gripper = state[GRIP] if self.gripper is None else self.gripper
            self.closed = self.closed + 1 if state[LEFT_GRIP] > LEFT_CLOSED else 0
            if self.closed >= self.grasp_ticks:
                self.stage = 'rejoin'
                print('hold_right: the left gripper has grasped, the right arm follows the policy', flush=True)
        if self.stage == 'off':
            return target
        out = np.array(target, dtype=float)
        if self.stage == 'hold':
            out[ARM] = self._towards(state[ARM], np.array(POSE))
            out[GRIP] = self.gripper
            return out
        gap = out[ARM] - state[ARM]
        self.rejoin_ticks -= 1
        if np.abs(gap).max() <= self.max_jump or np.abs(gap).max() > REJOIN_MAX_RAD or self.rejoin_ticks < 0:
            self.stage = 'off'  # near enough, or nothing this may hide: the run's own checks judge it
            return target
        out[ARM] = self._towards(state[ARM], out[ARM])
        return out

    def _towards(self, here, there):
        """One tick on the straight joint way: all joints slow down alike (cut one by one, the hand dips 10 cm on the way up)."""
        gap = there - here
        return here + gap * min(1.0, self.step / max(np.abs(gap).max(), 1e-9))
