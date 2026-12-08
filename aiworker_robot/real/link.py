"""RosLink: the one interface between the real robot service and ROS 2, and FakeLink, the one the tests use.

The service never imports rclpy. It asks a RosLink for the joint state and gives it trajectories, one controller at
a time; Ros2Link (ros2_link.py) is the real one, MujocoLink (mujoco_link.py) is the SG2 in MuJoCo, FakeLink here is a
robot in memory that cannot reach anything.
Times are seconds on the link's own clock (`now()`), a monotonic one: the robot's clock is never compared with ours.
"""
import math
import threading
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from .base import BaseState, scan_of_points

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


class BaseLink:
    """What a link that has a mobile base adds (additive: a link without one keeps these refusals and `has_base()` False).

    A base command is a velocity with a duration, never a latch: (vx, vy, wz) in the base frame (m/s, m/s, rad/s) for
    `duration_s` seconds on the link's clock, then the base stops by itself, so a service that stops renewing it stops the base.
    Nothing is judged here: the caps, the lidar stop and the Arm are the service's (api.py, base_drive.py)."""

    def has_base(self):
        """True when this link drives a base and reads its odometry and lidar."""
        return False

    def send_base_velocity(self, vx, vy, wz, duration_s):
        """Drive with this velocity for `duration_s` s (a newer call replaces it); LinkError when it cannot."""
        raise LinkError('this link has no base')

    def stop_base(self):
        """Stop the base now (nothing to do on a link without one)."""

    def base_pose(self):
        """The BaseState (odometry pose, the velocity applied now, stamp); None when none arrived yet."""
        raise LinkError('this link has no base')

    def scan(self):
        """The newest BaseScan (the merged lidar in base_link); None when none arrived yet."""
        raise LinkError('this link has no lidar')


def check_velocity(vx, vy, wz, duration_s):
    """LinkError unless the velocity is three finite numbers and the duration a finite number above 0."""
    values = (vx, vy, wz, duration_s)
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in values):
        raise LinkError('a base command needs finite numbers: %r' % (values,))
    if duration_s <= 0:
        raise LinkError('a base command needs a duration above 0, got %r' % (duration_s,))


class RosLink(BaseLink, ABC):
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

    def __init__(self, joint_names, base=False):
        self.positions = {name: 0.0 for name in joint_names}
        self.sent, self.cancel_calls = [], []
        self.mode, self.refuse, self.up = 'instant', False, True
        self.blocked = {}
        self._skew, self._frozen_stamp, self._open = 0.0, None, False
        self._goals, self._seen = [], 0
        self._arrived = threading.Condition()
        # the base is a point model (`base=True`): it integrates the velocity on the link's clock, no collision
        self.base, self.obstacles, self.base_commands = base, [], []  # obstacles: [(x, y)] points of the world
        self._pose, self._velocity, self._expires, self._integrated_at = [0.0, 0.0, 0.0], (0.0, 0.0, 0.0), 0.0, 0.0
        self._frozen_scan = None  # a stamp: the lidar stops publishing and its scan ages
        self._base_lock = threading.Lock()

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
        self.stop_base()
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

    # ----- the base: a point that moves with the commanded velocity until the command's duration is over -----
    def has_base(self):
        return self.base

    def add_wall(self, x, y_from, y_to, step=0.01):
        """Obstacle points along the line x = `x` from y_from to y_to (a wall the lidar can see)."""
        count = int(round((y_to - y_from) / step))
        self.obstacles += [(x, y_from + i * step) for i in range(count + 1)]

    def freeze_scan(self):
        """The lidar stops publishing: the scan keeps its stamp and ages."""
        self._frozen_scan = self.now()

    def send_base_velocity(self, vx, vy, wz, duration_s):
        if not self.base:
            raise LinkError('this link has no base')
        if self.refuse:
            raise LinkError('the fake link refuses to send')
        check_velocity(vx, vy, wz, duration_s)
        with self._base_lock:
            self._integrate()
            self._velocity, self._expires = (vx, vy, wz), self.now() + duration_s
            self.base_commands.append((vx, vy, wz, duration_s))

    def stop_base(self):
        with self._base_lock:
            self._integrate()
            self._velocity = (0.0, 0.0, 0.0)

    def base_pose(self):
        if not self.base:
            raise LinkError('this link has no base')
        with self._base_lock:
            self._integrate()
            vx, vy, wz = self._velocity
            return BaseState(*self._pose, vx, vy, wz, self.now())

    def scan(self):
        if not self.base:
            raise LinkError('this link has no lidar')
        with self._base_lock:
            self._integrate()
            stamp = self.now() if self._frozen_scan is None else self._frozen_scan
            return scan_of_points(self.obstacles, tuple(self._pose), stamp)

    def _integrate(self):
        """Move the point from the last look to now (or to the end of the command, if that came first); lock held."""
        now = self.now()
        end = min(now, self._expires)
        elapsed, x, y, yaw = end - self._integrated_at, *self._pose
        vx, vy, wz = self._velocity
        steps = max(1, int(elapsed / 0.01)) if elapsed > 0 else 0  # small steps: a turn bends the path
        dt = elapsed / steps if steps else 0.0
        for _ in range(steps):
            x +=(vx * math.cos(yaw) - vy * math.sin(yaw)) * dt
            y += (vx * math.sin(yaw) + vy * math.cos(yaw)) * dt
            yaw += wz * dt
        self._pose, self._integrated_at = [x, y, yaw], now  # past the command's end nothing moves, so `now` is the new mark
        if now >= self._expires:
            self._velocity = (0.0, 0.0, 0.0)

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
