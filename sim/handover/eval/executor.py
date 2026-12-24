"""The client side of `vla_bin` on a simulated clock, built from the real code.

From vlaserve: ActionQueue (latest chunk wins, stale actions dropped). From vla_bin: the arm smoothing, the speed cut,
the jump stop, the joint limits, the end-of-run rules (DoneTracker) and the camera preparation. Only the threads and the
wall clock of ChunkExecutor.run are replaced by ticks, so that a run repeats exactly.
"""
import contextlib
import importlib
import os
import sys
import threading
import types
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[3]
NO_CUT = 1e9  # rad/s: a speed limit that never cuts


def _paths():
    """The checkouts beside this repo that the real client code needs."""
    for variable, sibling in (("ROBOT_BODY_DIR", "robot_body"), ("AIWORKER_VLASERVE_DIR", "vlaserve")):
        path = str(Path(os.environ.get(variable) or REPO.parent / sibling))
        if path not in sys.path:
            sys.path.append(path)
    if str(REPO) not in sys.path:
        sys.path.append(str(REPO))


def real():
    """(ActionQueue, vla_bin, _vla_io): the modules the real robot runs."""
    _paths()
    for name in ("httpx", "msgpack"):  # vlaserve.client imports its transport; only its pure queue is used here
        try:
            importlib.import_module(name)
        except ImportError:
            sys.modules[name] = types.ModuleType(name)
    client = importlib.import_module("vlaserve.client")
    skills = "aiworker_robot.skills."
    return client.ActionQueue, importlib.import_module(skills + "vla_bin"), importlib.import_module(skills + "_vla_io")


class SimArms:
    """vla_bin's robot side: reads the joints of the sim, keeps the last command (cut to the joint limits as RosIO does)."""

    def __init__(self, read_state, start, limits, names):
        self.read_state = read_state
        self.command = np.array(start, np.float32)
        self.low, self.high = (np.array([limits[n][i] for n in names], np.float32) for i in (0, 1))

    def send(self, action):
        self.command = np.clip(np.asarray(action, np.float32), self.low, self.high)

    def hold(self):
        self.command = np.asarray(self.read_state(), np.float32)


class ChunkLoop:
    """ChunkExecutor.run, one call per tick: the same refill rule and queue; an answer arrives `latency` ticks later."""

    def __init__(self, queue, infer, latency):
        """infer(executed) -> (chunk of actions, n_action_steps), asked from the observation of this instant."""
        self.queue, self.infer, self.latency = queue, infer, max(1, int(latency))
        self.refill_at, self.pending, self.ticks, self.requests = None, None, 0, 0

    def tick(self):
        """The action of this tick, or None while there is nothing to execute."""
        if self.pending and self.pending[0] <= self.ticks:
            _, chunk, n_action_steps, executed_at_obs = self.pending
            if self.queue.execute_steps is None:
                self.queue.execute_steps = min(n_action_steps or len(chunk), len(chunk))
            if self.refill_at is None:
                self.refill_at = max(1, self.queue.execute_steps // 2)
            self.queue.on_chunk(chunk, executed_at_obs)
            self.pending = None
        need = self.refill_at is None or len(self.queue) <= self.refill_at
        action = self.queue.pop()
        if need and self.pending is None:
            executed = self.queue.executed
            chunk, n_action_steps = self.infer(executed)
            self.pending = (self.ticks + self.latency, chunk, n_action_steps, executed)
            self.requests += 1
        self.ticks += 1
        return action


@contextlib.contextmanager
def speed_limits(vla_bin, cut):
    """vla_bin.CONFIG with its speed limits (cut=True) or without them, restored afterwards."""
    keys = ("arm_speed_limit", "gripper_speed_limit")
    before = {k: vla_bin.CONFIG[k] for k in keys}
    if not cut:
        vla_bin.CONFIG.update({k: NO_CUT for k in keys})
    try:
        yield
    finally:
        vla_bin.CONFIG.update(before)


def make_run(vla_bin, arms, condition, fps):
    """vla_bin's own per-action step (smoothing, safety, end rules) around the sim arms."""
    release = condition["release_s"] or None
    done = vla_bin.DoneTracker(fps, still_seconds=vla_bin.CONFIG["still_seconds"], release_seconds=release) if release else None
    smooth = None if condition["smooth"] >= 1 else condition["smooth"]
    return vla_bin._Run(arms, True, None, done, threading.Event(), None, smooth)
