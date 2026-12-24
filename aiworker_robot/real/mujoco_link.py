"""MujocoLink: the SG2 in MuJoCo behind the RosLink interface, so that the ONE motion service (RealApi) runs on the sim.

The service does not know which link it has: it asks for the joint state and sends trajectories, one controller at a time.
Here a physics thread steps the scene of MujocoWorld in real time and, each tick, sets the position servos to where the
active trajectories say the joints must be (linear between the points, from the pose at the start). Units are radians (m for
the lift), as on the robot; the clock is the wall clock, so a stuck physics thread makes the state stale like a dead robot.

How a goal ends, as the Link contract (link.py) says and FakeLink does:
  succeeded  the last point's time has passed and the measured joints are within tolerance of it and at rest;
  aborted    they are not within SETTLE_S of the last point (a joint pushes on something): the servos then hold where they are;
  canceled   cancel() or cancel_all() (also a newer goal on one of the same joints): the servos hold where the joints are;
  rejected   the controller does not own one of the joints, like a joint_trajectory_controller refusing the goal.
A trajectory that cannot even be sent (link not open, unknown controller, bad times) is a LinkError, like Ros2Link.
The fingers are driven only when the profile states the open and closed angles (profile.grippers); else `unsupported`.
The base (BaseLink) is a kinematic body: each tick moves it by the velocity command and the scene stops it (mujoco_base.py).
Needs mujoco and the robot model: import it for a sim link only (python -m aiworker_robot.real --link mujoco).
"""
import logging
import os
import threading
import time
from types import SimpleNamespace

from robot_body.sim_rate import RateMeter, validate_rate

from .link import ABORTED, CANCELED, REJECTED, SUCCEEDED, Goal, GoalOutcome, LinkError, RosLink, Sample, check_velocity
from .mujoco_base import KinematicBase
from .mujoco_world import DEFAULT_SCENE, MujocoWorld
from .ros2_link import goal_fields

LOG = logging.getLogger('aiworker_robot.real')
TICK_S = 0.01  # sim seconds per control tick: the state is published and the servos are set at 100 Hz, like the robot
SETTLE_S = 2.0  # after the last point's time the joints may take this long to arrive before the goal is aborted
TOLERANCE_RAD = 0.01  # a revolute joint within this of the last point has arrived (the sim's tolerance, robot.yaml)
TOLERANCE_M = 0.003  # the lift within this has arrived (robot.yaml)
REST_SPEED = 0.01  # rad/s or m/s: a joint slower than this has stopped (a goal succeeds when it is near AND at rest)
DEAD_BAND_SHARE = 4.0  # a servo's dry-friction dead band is brought under 1/this of the goal tolerance (_trim_friction)
START_WAIT_S = 10.0  # open() waits this long for the physics thread's first state
STOP_WAIT_S = 5.0  # close() waits this long for the physics thread to end


class _MujocoGoal(Goal):
    """One trajectory of one controller: the joints, the times, and how it ended."""

    def __init__(self, link, controller, joints, rows, start, started_at):
        self.link, self.controller, self.joints = link, controller, list(joints)
        self.knots = [(0.0, dict(start))] + [(seconds + nanoseconds / 1e9, dict(zip(joints, values)))
                                             for values, seconds, nanoseconds in rows]  # (time since start, {joint: value})
        self.started_at = started_at  # sim time of the goal's start
        self._ended = threading.Event()
        self._outcome = None

    @property
    def duration_s(self):
        return self.knots[-1][0]

    @property
    def final(self):
        return self.knots[-1][1]

    def target_at(self, elapsed):
        """{joint: where it must be} `elapsed` seconds after the start: linear between the knots, then the last one."""
        if elapsed >= self.duration_s:
            return dict(self.final)
        for (t0, before), (t1, after) in zip(self.knots, self.knots[1:]):
            if elapsed < t1:
                share = (elapsed - t0) / (t1 - t0)
                return {name: before[name] + (after[name] - before[name]) * share for name in self.joints}
        return dict(self.final)

    def finish(self, status, message=''):
        """End the goal (the first ending stays); True when this call ended it."""
        if self._outcome is not None:
            return False
        self._outcome = GoalOutcome(status, message)
        self._ended.set()
        return True

    def wait(self, timeout_s):
        return self._outcome if self._ended.wait(timeout_s) else None

    def cancel(self):
        self.link.cancel_goal(self, 'cancelled')


class MujocoLink(RosLink):
    """`profile` is the RealProfile (the joints, the controllers, the fingers' map, the ready pose)."""

    def __init__(self, profile, scene=DEFAULT_SCENE, odom_noise=0.0, seed=None, odom_bias=(0.0, 0.0), rate=1.0):
        """`rate`: sim seconds per wall second (the start resolves it with robot_body.sim_rate; 1 = as the robot)."""
        self.profile = profile
        self._rate = validate_rate(rate)
        self._meter, self._meter_lock = RateMeter(), threading.Lock()  # the pace reached, read by /health
        self.world = self._make_world(scene, profile.poses.get('ready', {}))
        self._indices = self._find_joints()  # {joint: (qpos address, actuator)}
        self._trim_friction()
        self._steps = max(1, round(TICK_S / self.world.model.opt.timestep))  # physics steps in one tick
        self._active = []  # goals that run
        self._hold = self._measured()  # {joint: where its servo is told to be}; written to the actuators every tick
        self._sample = None  # the newest Sample, set by the physics thread
        self._guard = threading.Lock()  # open and close, one at a time
        self._window = None  # the 3D window of VIEW=1
        self._thread, self._stop, self._error = None, threading.Event(), ''
        self._fed = threading.Event()  # the first state has been published
        # the base: only a profile that states where its lidars sit has one; odom_noise = relative error of every odometry step
        tick_s = self._steps * self.world.model.opt.timestep  # sim seconds one tick advances
        self._base = KinematicBase(self.world.model, self.world.data, profile.lidars, tick_s, odom_noise, seed, odom_bias) \
            if profile.lidars else None

    def _make_world(self, scene, ready):
        """The world this link steps; a sim with a scene built in code returns its own (sim/handover/ros_sim.py)."""
        return MujocoWorld(scene, ready)

    def _command_servos(self):
        """Set every position servo to where its joint is told to be; the caller holds the world's lock."""
        for name, target in self._hold.items():
            self.world.data.ctrl[self._indices[name][1]] = target

    def _tolerance(self, name):
        """How near a joint must be to its target for a goal to have arrived: rad, or m for the lift."""
        return TOLERANCE_M if self.profile.joints[name].kind == 'prismatic' else TOLERANCE_RAD

    def _trim_friction(self):
        """Lower the dry friction of a joint whose servo cannot get through it to the goal's tolerance.

        A servo with gain kp stops where kp * error = f, the friction loss of its joint: up to f / kp before its target. The SG2
        lift (f 100 N, kp 10000 N/m) stopped 0.01 m short, more than the 0.003 m a goal is judged by: every lift step aborted.
        The friction is brought down so that the dead band is a share of the tolerance; the servo's gain, and with it the force
        it can push with against an obstacle, stay the model's own."""
        model = self.world.model
        for name, (_, servo, dof) in self._indices.items():
            gain = model.actuator_gainprm[servo][0]
            widest = gain * self._tolerance(name) / DEAD_BAND_SHARE  # the friction a servo of this gain can get through
            if gain > 0 and model.dof_frictionloss[dof] > widest:
                LOG.info('joint %s: friction loss %g lowered to %g (the servo of gain %g stopped %.4f short of a tolerance of %g)',
                         name, model.dof_frictionloss[dof], widest, gain, model.dof_frictionloss[dof] / gain, self._tolerance(name))
                model.dof_frictionloss[dof] = widest

    def _find_joints(self):
        """{joint: (qpos address, actuator index, dof address)} of every profile joint; LinkError for one the model lacks."""
        model, found = self.world.model, {}
        for name in self.profile.joints:
            try:
                joint = model.joint(name)
            except KeyError as err:
                raise LinkError('the scene has no joint %s of the profile' % name) from err
            servos = [i for i in range(model.nu) if model.actuator_trnid[i, 0] == joint.id]
            if not servos:
                raise LinkError('the scene has no actuator for the joint %s' % name)
            found[name] = (int(joint.qposadr[0]), servos[0], int(joint.dofadr[0]))
        return found

    def _measured(self):
        """{joint: position} of the profile's joints now; the caller holds the world's lock or is the constructor."""
        return {name: float(self.world.data.qpos[address]) for name, (address, _, _) in self._indices.items()}

    # ----- RosLink -----
    def open(self):
        with self._guard:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop.clear()
            self._error = ''
            self._fed.clear()
            self._thread = threading.Thread(target=self._run, daemon=True, name='mujoco-physics')
            self._thread.start()
        if not self._fed.wait(START_WAIT_S) or self._error:
            raise LinkError('the MuJoCo physics did not start: %s' % (self._error or 'no first state'))
        self._open_window()

    def _open_window(self):
        """VIEW=1 (make run SIM=mujoco VIEW=1): a 3D window over a private copy of the world; it never reaches the physics.
        A window that cannot open (no display, no GLFW) is logged and the sim runs on without it."""
        if os.environ.get('VIEW') != '1' or self._window is not None:
            return
        try:
            from robot_body.unified import window  # noqa: PLC0415  (only a viewed sim needs robot_body's viewer)
            # the viewer reads model, data and the step lock of what it follows
            followed = SimpleNamespace(model=self.world.model, data=self.world.data, _lock=self.world.lock)
            self._window = window.open_mujoco(followed)
            LOG.info('VIEW=1: the 3D window is open')
        except Exception as err:  # noqa: BLE001  (a lost window must not stop the sim)
            LOG.warning('VIEW=1: no 3D window: %s: %s', type(err).__name__, err)

    def close(self):
        with self._guard:
            thread, self._thread = self._thread, None
        if self._window is not None:
            self._window.close()
            self._window = None
        if thread is None:
            return
        self.cancel_all()
        self.stop_base()
        self._stop.set()
        thread.join(STOP_WAIT_S)
        self.world.close()

    def now(self):
        return time.monotonic()

    def connected(self):
        thread = self._thread
        return thread is not None and thread.is_alive() and not self._error

    def sample(self):
        return self._sample

    def sim_world(self):
        return self.world

    # ----- SimRateHooks (robot_body.sim_rate): sim seconds per wall second -----
    def set_rate(self, rate):
        """Run at `rate` from the next tick on; SimRateError (a ValueError) for a rate outside 0 < rate <= MAX_SIM_RATE."""
        rate = validate_rate(rate)
        with self._meter_lock:
            self._rate = rate
            self._meter.restart()  # the old window measured another pace

    def rate(self):
        return self._rate

    def achieved(self):
        """Sim seconds per wall second over the last seconds; None until known."""
        with self._meter_lock:
            return self._meter.achieved()

    def _note_sim_time(self, sim_time):
        with self._meter_lock:
            self._meter.note(sim_time)

    def hold(self, positions):
        """Tell the servos to stay at `positions` {joint: value} (the shadow took a pose); unknown joints are ignored."""
        with self.world.lock:
            self._hold.update({name: value for name, value in positions.items() if name in self._hold})

    # ----- BaseLink: a velocity with a duration, the odometry, the lidar -----
    def has_base(self):
        return self._base is not None

    def send_base_velocity(self, vx, vy, wz, duration_s):
        if self._base is None:
            raise LinkError('this profile states no lidar mounts, so the sim has no base')
        if not self.connected():
            raise LinkError('the MuJoCo link is not open')
        check_velocity(vx, vy, wz, duration_s)
        # the base driver plans in wall seconds (duration, watchdog): per sim second the base goes 1/rate as fast,
        # so the distance of a planned move is the same at any rate (the base is not sped up)
        scale = 1.0 / self._rate
        with self.world.lock:
            self._base.command(vx * scale, vy * scale, wz * scale, self.now() + duration_s)

    def stop_base(self):
        if self._base is not None:
            with self.world.lock:
                self._base.stop()

    def base_pose(self):
        """The BaseState of the odometry; its stamp is the physics thread's last tick (a stuck thread makes it age)."""
        return self._base_state(truth=False)

    def true_base_pose(self):
        """Where the body really is (the odometry may carry noise); for tests and for a scorer, never for the robot."""
        return self._base_state(truth=True)

    def _base_state(self, truth):
        if self._base is None:
            raise LinkError('this link has no base')
        with self.world.lock:
            return self._base.state(self._sample.stamp if self._sample else self.now(), truth)

    def scan(self):
        if self._base is None:
            raise LinkError('this link has no lidar')
        with self.world.lock:
            return self._base.scan(self._sample.stamp if self._sample else self.now())

    def send_trajectory(self, controller, joints, points):
        if not self.connected():
            raise LinkError('the MuJoCo link is not open')
        owned = self.profile.controllers.get(controller)
        if owned is None:
            raise LinkError('no controller named %r' % controller)
        try:
            names, rows = goal_fields(joints, points)
        except ValueError as err:
            raise LinkError('trajectory refused before sending: %s' % err) from err
        times = [seconds + nanoseconds / 1e9 for _, seconds, nanoseconds in rows]
        if any(later <= earlier for earlier, later in zip(times, times[1:])):
            raise LinkError('trajectory refused before sending: the times must rise')
        if set(names) & set(self.profile.finger_arms()) and not self.profile.grippers:
            raise LinkError('unsupported: the profile %s does not state which finger angle is open and which is closed, '
                            'so the fingers are not driven' % self.profile.name)
        with self.world.lock:
            goal = _MujocoGoal(self, controller, names, rows, self._measured(), self.world.data.time)
            if not set(names) <= set(owned):  # the controller does not own a joint: it refuses the goal
                goal.finish(REJECTED, 'the controller %s does not own: %s' % (controller, ', '.join(sorted(set(names) - set(owned)))))
                return goal
            for older in [item for item in self._active if set(item.joints) & set(names)]:
                self.cancel_goal(older, 'preempted by a newer goal')  # one goal per joint, like the real controller
            self._active.append(goal)
        return goal

    def cancel_all(self):
        for goal in list(self._active):
            self.cancel_goal(goal, 'cancelled')

    def cancel_goal(self, goal, message):
        """End one goal as canceled; its joints then hold where they are."""
        with self.world.lock:
            if goal.finish(CANCELED, message):
                measured = self._measured()
                self._hold.update({name: measured[name] for name in goal.joints})
            if goal in self._active:
                self._active.remove(goal)

    # ----- the physics thread -----
    def _run(self):
        """Step the world until stopped, `rate` sim s per wall s; a failure ends the thread (the link is down)."""
        due = time.monotonic()
        try:
            while not self._stop.is_set():
                self._tick()
                due += TICK_S / self._rate  # the wall period of one tick (TICK_S sim seconds)
                late = due - time.monotonic()
                if late > 0:
                    self._stop.wait(late)  # also wakes at once when the link is closed
                elif late < -1.0:
                    due = time.monotonic()  # far behind (a slow machine): sim time runs slower, it does not catch up
        except Exception as err:  # noqa: BLE001  (any failure of the engine: the link is down, the goals are aborted)
            LOG.exception('the MuJoCo physics stopped')
            self._error = repr(err)
            with self.world.lock:
                for goal in list(self._active):
                    goal.finish(ABORTED, 'the physics stopped: %s' % self._error)
                self._active.clear()
            self._fed.set()  # open() must not wait for a thread that is gone

    def _tick(self):
        """Follow the goals, set the servos, advance one tick of physics, publish the state."""
        with self.world.lock:
            data = self.world.data
            for goal in list(self._active):
                self._follow(goal, data.time - goal.started_at)
            self._command_servos()
            if self._base is not None:
                self._base.tick(self.now())  # the base moves before the physics step, so the step sees its new pose
            self.world.step(self._steps)
            self._sample = Sample(self._measured(), self.now())
            self._note_sim_time(data.time)
        self._fed.set()

    def _follow(self, goal, elapsed):
        """Put the goal's target for this moment into the hold; end the goal when its last point has been reached."""
        self._hold.update(goal.target_at(elapsed))
        if elapsed < goal.duration_s:
            return
        measured = self._measured()
        missed = self._missed(goal, measured)
        late = elapsed > goal.duration_s + SETTLE_S  # the joints have had their time to settle
        if not missed and (late or self._at_rest(goal)):
            goal.finish(SUCCEEDED)
        elif missed and late:
            self._hold.update({name: measured[name] for name in goal.joints})  # hold, do not keep pushing on the obstacle
            goal.finish(ABORTED, 'stopped short of the target: %s' % missed)
        else:
            return  # still settling
        self._active.remove(goal)

    def _at_rest(self, goal):
        """True when none of the goal's joints is still moving (the servo has settled)."""
        velocities = self.world.data.qvel
        return all(abs(velocities[self._indices[name][2]]) <= REST_SPEED for name in goal.joints)

    def _missed(self, goal, measured):
        """The sentence of the first joint that is not within tolerance of the last point, else ''."""
        for name in goal.joints:
            if abs(measured[name] - goal.final[name]) > self._tolerance(name):
                return '%s is at %.4f, wanted %.4f' % (name, measured[name], goal.final[name])
        return ''
