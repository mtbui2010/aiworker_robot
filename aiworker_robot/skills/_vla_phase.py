"""Which phase of the bin-the-bottle task the arms are in, from the joint and gripper states seen so far (never backwards).

A copy of the rule of the training code (ft/sg2_1223/plan/phase.py, `phases`); tools/check_vla_mix.py compares the two on recorded demos.

    start     until the left hand is 10 cm from where it was first seen
    grasp     until the left gripper closes
    carry     until the right hand is 10 cm from where it was as the left gripper closed
    handover  until the right gripper closes
    after     carry to the bin and release
"""
import threading

import numpy as np

from ..profile import PROFILE_DIR
from ..urdf_kinematics import UrdfModel

NAMES = ('start', 'grasp', 'carry', 'handover', 'after')
MOVED_CM = 10.0  # phase.py MOVED_CM
# phase.py gripper_thresholds(): (min + max) / 2 of the gripper state over data_1223/lerobot/sg2_1223_train (78 episodes), rad
LEFT_CLOSED = 0.5338253335794434
RIGHT_CLOSED = 0.5514661030611023
URDF = PROFILE_DIR / 'ffw_sg2' / 'ffw_sg2_follower.urdf'  # the URDF the training FK (ft/analysis/fk_sg2.py) reads

_model = None


def hand_cm(side, joints):
    """Position (cm) of the end effector of arm `side` ('l' or 'r') for its 7 joints; the lift is left out, as in training."""
    global _model
    if _model is None:
        _model = UrdfModel.from_file(URDF)
    q = {'arm_%s_joint%d' % (side, i + 1): float(value) for i, value in enumerate(joints)}
    position, _ = _model.forward('end_effector_%s_link' % side, q)
    return np.array(position) * 100.0


class PhaseTracker:
    """Push every 16-D state read; update() returns the phase name. Safe to call from the two threads of ChunkExecutor."""

    def __init__(self):
        self.index = 0
        self._left_start = None  # left hand position of the first state seen
        self._waiting = None  # right hand position as the left gripper closed
        self._lock = threading.Lock()

    @property
    def phase(self):
        return NAMES[self.index]

    def update(self, state):
        state = np.asarray(state, dtype=float)
        with self._lock:
            if self._left_start is None:
                self._left_start = hand_cm('l', state[0:7])
            # several phases may end on one state, as in phase.py
            while self.index < len(NAMES) - 1 and self._leaves(state):
                self.index += 1
                if NAMES[self.index] == 'carry':
                    self._waiting = hand_cm('r', state[8:15])
            return NAMES[self.index]

    def _leaves(self, state):
        """True when `state` ends the current phase."""
        if self.index == 0:
            return np.linalg.norm(hand_cm('l', state[0:7]) - self._left_start) >= MOVED_CM
        if self.index == 1:
            return state[7] > LEFT_CLOSED
        if self.index == 2:
            return np.linalg.norm(hand_cm('r', state[8:15]) - self._waiting) >= MOVED_CM
        return state[15] > RIGHT_CLOSED
