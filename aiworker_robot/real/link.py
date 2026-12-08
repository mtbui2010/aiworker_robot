"""RosLink: the one interface between the real robot service and ROS 2, and FakeLink, the one the tests use.

The service never imports rclpy. It asks a RosLink for the joint state and gives it trajectories, one controller at
a time; Ros2Link (ros2_link.py) is the real one, MujocoLink (mujoco_link.py) is the SG2 in MuJoCo, FakeLink here is a
robot in memory that cannot reach anything.
Times are seconds on the link's own clock (`now()`), a monotonic one: the robot's clock is never compared with ours.
"""
import threading
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

# how a goal ends; a goal that is still running has no outcome yet
SUCCEEDED, ABORTED, CANCELED, REJECTED = 'succeeded', 'aborted', 'canceled', 'rejected'


class LinkError(RuntimeError):
    """The link to the robot cannot do what was asked (no ROS, no controller, goal not sent)."""


@dataclass(frozen=True)
class Sample:
    """One reading of /joint_states: {joint: position} and when it ARRIVED, on the link's clock."""

    positions: dict
    stamp: float


@dataclass(frozen=True)
class TrajectoryPoint:
    """Where the named joints must be `time_s` seconds after the goal starts."""

    positions: dict
    time_s: float


@dataclass(frozen=True)
class GoalOutcome:
    """How a goal ended: one of the four words above and what the controller said."""

    status: str
    message: str = ''


class Goal(ABC):
    """One trajectory sent to one controller."""

    @abstractmethod
    def wait(self, timeout_s):
        """The GoalOutcome once the goal has ended, else None after `timeout_s` seconds."""

    @abstractmethod
    def cancel(self):
        """Ask the controller to stop this goal; it then holds where it is."""


class RosLink(ABC):
    """Read the joint state, send a trajectory to a controller, cancel, tell the time."""

    # True only for a link that drives the robot's own hardware (Ros2Link): an `assumed` finger angle is then refused
    # unless the profile allows it (RealApi). A sim or fake link moves the grippers whatever the angles are.
    HARDWARE = False

    @abstractmethod
    def open(self):
        """Start the link (LinkError when it cannot); calling it twice is fine."""

    @abstractmethod
    def close(self):
        """Cancel what runs and release the link; calling it twice is fine."""

    @abstractmethod
    def now(self):
        """Seconds on a monotonic clock."""

    @abstractmethod
    def connected(self):
        """True while the robot's controllers answer; False = the link is down."""

    @abstractmethod
    def sample(self):
        """The newest Sample, or None when none arrived yet."""

    @abstractmethod
    def send_trajectory(self, controller, joints, points):
        """Send `points` (TrajectoryPoint, time rising) for `joints` to `controller`; returns a Goal.

        LinkError when the goal cannot be sent. Nothing is judged here: limits and steps are the service's."""

    @abstractmethod
    def cancel_all(self):
        """Cancel every goal that runs, on every controller."""

    def sim_world(self):
        """The simulated world behind the link (MujocoWorld: scene, cameras, items), or None when the link is a robot.

        The service offers its scene routes only when this is not None."""
        return None


@dataclass
class SentGoal:
    """What a FakeLink was asked to send."""

    controller: str
    joints: list
    points: list


class FakeGoal(Goal):
    """A goal of a FakeLink: it ends when the link finishes it."""

    def __init__(self, link, controller):
        self.link, self.controller = link, controller
        self._ended = threading.Event()
        self._outcome = None

    def finish(self, status, message=''):
        """End the goal (the first ending stays)."""
        if self._outcome is None:
            self._outcome = GoalOutcome(status, message)
            self._ended.set()

    def wait(self, timeout_s):
        return self._outcome if self._ended.wait(timeout_s) else None

    def cancel(self):
        self.link.cancel_calls.append(self.controller)
        self.finish(CANCELED, 'cancelled')


@dataclass
class _Behaviour:
    """What a FakeLink does with the next goals."""

    mode: str = 'instant'  # instant = arrive at once | hold = stay open until finished | reject = refused by the controller
    refuse: bool = False  # send_trajectory raises LinkError
    up: bool = True  # connected()
    blocked: dict = field(default_factory=dict)  # {joint: position it cannot pass}: the goal aborts there


class FakeLink(RosLink):
    """A robot in memory. `sent` lists every trajectory, `cancel_calls` every cancel; the clock can jump."""

    def __init__(self, joint_names):
        self.positions = {name: 0.0 for name in joint_names}
        self.sent, self.cancel_calls = [], []
        self.mode, self.refuse, self.up = 'instant', False, True
        self.blocked = {}
        self._skew, self._frozen_stamp, self._open = 0.0, None, False
        self._goals, self._seen = [], 0
        self._arrived = threading.Condition()

    # ----- the clock and the state, as the tests move them -----
    def advance(self, seconds):
        """Jump the link's clock forward."""
        self._skew += seconds

    def freeze(self):
        """The robot stops publishing: the state keeps its stamp and ages."""
        self._frozen_stamp = self.now()

    def unfreeze(self):
        self._frozen_stamp = None

    def wait_for_goal(self, timeout_s=5.0):
        """Block until a goal that was not waited for yet has been sent; returns it."""
        with self._arrived:
            if not self._arrived.wait_for(lambda: len(self.sent) > self._seen, timeout_s):
                raise AssertionError('no goal was sent')
            self._seen += 1
            return self.sent[self._seen - 1]

    # ----- RosLink -----
    def open(self):
        self._open = True

    def close(self):
        self.cancel_all()
        self._open = False

    def now(self):
        return time.monotonic() + self._skew

    def connected(self):
        return self.up

    def sample(self):
        stamp = self.now() if self._frozen_stamp is None else self._frozen_stamp
        return Sample(dict(self.positions), stamp)

    def send_trajectory(self, controller, joints, points):
        if self.refuse:
            raise LinkError('the fake link refuses to send')
        goal = FakeGoal(self, controller)
        with self._arrived:
            self.sent.append(SentGoal(controller, list(joints), list(points)))
            self._goals.append(goal)
            self._arrived.notify_all()
        if self.mode == 'reject':
            goal.finish(REJECTED, 'the controller refused the goal')
        elif self.mode == 'instant':
            self._arrive(goal, joints, points[-1].positions)
        return goal

    def cancel_all(self):
        self.cancel_calls.append('all')
        for goal in list(self._goals):
            goal.finish(CANCELED, 'cancelled')

    def _arrive(self, goal, joints, target):
        """The robot reaches the last point, or stops at a blocked joint and aborts."""
        status = SUCCEEDED
        for name in joints:
            limit = self.blocked.get(name)
            value = target[name]
            if limit is not None and (value - limit) * (self.positions[name] - limit) <= 0:
                value, status = limit, ABORTED  # the joint meets the obstacle
            self.positions[name] = value
        goal.finish(status, '' if status == SUCCEEDED else 'stopped short of the target')
