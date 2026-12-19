"""RealApi: the robot service of the REAL robot, behind the safety layer. It answers what robot_body's RobotAPI does
for the sim (state, command, cancel, estop, tool pose, health) so that MotionClient and the skills run unchanged.

Safety, in the order a command meets it:
  - the service starts DISARMED; `arm()` is the one way to allow motion, `disarm()` / `stop()` / `estop()` end it;
  - a command is refused while disarmed or e-stopped; limits are the profile's; a step is clipped (plan.py);
  - the watchdog (a thread, and every running move) disarms and cancels when the joint state is stale (> stale_s) or
    the link is down; nothing re-arms by itself, and the e-stop latch is never cleared except by `clear_estop()`;
  - `stop()` cancels the running goals (the controllers then hold where they are) and stops the base;
  - the base (base_drive.py) needs Arm like the arms, is held to speed caps (clipped and reported), a command watchdog and a
    lidar stop, and stops with stop, disarm and the e-stop.
Nothing here talks to ROS: the injected RosLink does, so a test can use a FakeLink.
"""
import logging
import math
import socket
import threading
from dataclasses import dataclass
from pathlib import Path

from robot_body.unified import png
from robot_body.unified.capabilities.joints import Unreachable
from robot_body.unified.latch import LatchFile, Unsaved
from robot_body.unified.result import Result
from robot_body.unified.service import HttpError

from . import plan as planning
from .base import BaseConfig
from .base_drive import BaseDrive
from .link import ABORTED, CANCELED, REJECTED, SUCCEEDED, GoalOutcome, LinkError
from .safety import SafetyConfig

LOG = logging.getLogger('aiworker_robot.real')
DEVICE = 'real'  # the `device` of every Result
WATCH_PERIOD_S = 0.25  # how often the watchdog thread looks
STEADY_S = 0.2  # a state that did not change for this long has settled
STEADY_RAD = 1e-4  # ... "did not change" = less than this
CANCEL_GRACE_S = 5.0  # a timed-out move whose cancel is not answered after this long is given up
FRAME = 'base'  # the frame of a tool pose
NOT_SERVED = ('base', 'camera', 'lidar')  # what this service does not offer (CONTRACT_real.md scope; a sim link has cameras)
UNSUPPORTED_SCENE = 'unsupported: the robot has no camera or scene to read here, only the sim link (--link mujoco) does'


@dataclass
class _Running:
    """A goal in flight and the joints it moves."""

    goal: object
    joints: set


class RealApi:
    """Thread safe: a command blocks its caller; stop, estop, arm and disarm come from other threads."""

    command_guard = None  # robot_body's shadow guard: joint sets -> '' or why to refuse (docs/shadow.md); None = off

    def __init__(self, profile, link, config=None, kinematics=None, latch_dir=None, watchdog=True, name='ros2',
                 base_config=None):
        self.profile, self.link = profile, link
        self.config = config or SafetyConfig()
        # the base (swerve): the caps are the profile's `base.limits` facts unless a config is given; driven by base_drive.py
        self.base = BaseDrive(link, base_config or BaseConfig.from_facts(profile.base_limits), self._refusal,
                              lambda: self._note)
        self.kinematics = kinematics  # robot_body ArmKinematics, or None: no tool pose and no straight line
        self.name = name
        self._lock = threading.RLock()
        self._armed = False  # START DISARMED
        self._note = 'the service starts disarmed'  # why it is not armed, or what happened last
        self._running = {}  # {controller: _Running}
        self._commanded = {}  # {finger joint: the angle it was told}, for `commanded_width`
        self._stops = 0  # how many times stop() was called (the Stop button, a cancel): see stop()
        self._closed = False
        self._stop_watch = threading.Event()
        self._latch = Unsaved() if latch_dir is None else LatchFile(
            Path(latch_dir) / ('estop_latched.aiworker-real.%s' % socket.gethostname()))
        self._estopped = bool(self._latch.left())  # a stop pressed before a restart still stands
        if self._estopped:
            self._note = 'an emergency stop from an earlier run is still latched: %s' % self._latch.left()
        self.link.open()
        self._watcher = None
        if watchdog:
            self._watcher = threading.Thread(target=self._watch, daemon=True, name='real-watchdog')
            self._watcher.start()

    # ----- lifecycle -----
    def close(self):
        """Stop the watchdog, cancel what runs, disarm and close the link; calling it twice is fine."""
        with self._lock:
            if self._closed:
                return
            self._closed = True
            self._armed = False
            self._note = 'the service is closed'
        self._stop_watch.set()
        self._cancel_goals()
        self.link.close()

    def _watch(self):
        while not self._stop_watch.wait(WATCH_PERIOD_S):
            try:
                self.check_watchdog()
            except Exception:  # noqa: BLE001  (the watchdog must outlive one bad reading)
                LOG.exception('watchdog')

    # ----- what the link says -----
    def _reading(self):
        """(sample, why): a fresh, finite reading of every joint of the profile, else None and why not."""
        sample = self.link.sample()
        if sample is None:
            return None, 'no joint state has arrived yet'
        age = self.link.now() - sample.stamp
        if age > self.config.stale_s:
            return None, 'the joint state is stale (%.1f s old, the limit is %.1f s)' % (age, self.config.stale_s)
        bad = sorted(name for name in self.profile.joints
                     if not isinstance(sample.positions.get(name), (int, float))
                     or not math.isfinite(sample.positions[name]))
        if bad:
            return None, 'the joint state is stale or invalid for: %s' % ', '.join(bad[:4])
        return sample, ''

    def _problem(self):
        """Why motion must not go on (link down, state stale), else ''."""
        if not self.link.connected():
            return 'the link to the robot is down'
        return self._reading()[1]

    def check_watchdog(self):
        """Disarm and cancel when the link is down or the joint state is stale; harmless when disarmed."""
        with self._lock:
            problem = self._problem()
            if problem and self._armed and not self._closed:
                self._disarm_locked('watchdog: %s; disarmed and the running goals cancelled' % problem)

    def _disarm_locked(self, why, level=logging.WARNING):
        self._armed = False
        self._note = why
        LOG.log(level, why)  # the watchdog's disarm is a warning, the operator's is not
        self._cancel_goals()

    def _cancel_goals(self):
        """Cancel the goals this service started, then every goal of the link; the controllers hold. The base stops too."""
        self.base.halt()  # first: it is the part that moves the robot over the floor
        with self._lock:
            running = list(self._running.values())
        for item in running:
            item.goal.cancel()
        try:
            self.link.cancel_all()
        except LinkError as err:
            LOG.error('cancel_all: %s', err)
            return str(err)
        return ''

    # ----- safety: arm, disarm, stop, estop -----
    def arm(self):
        """Allow motion; refused while e-stopped, with the link down or with a stale joint state."""
        with self._lock:
            if self._closed:
                return _answer(False, 'the service is closed')
            if self._estopped:
                return _answer(False, 'refused: the emergency stop is latched (clear it first, then arm)')
            problem = self._problem()
            if problem:
                return _answer(False, 'refused: %s' % problem)
            self._armed, self._note = True, 'armed'
            LOG.info('ARMED')
            return _answer(True, 'armed: commands are accepted, one step of at most %g rad / %g m each'
                           % (self.config.step_rad, self.config.step_m))

    def disarm(self):
        """Refuse commands again and cancel the running goals."""
        with self._lock:
            self._disarm_locked('disarmed on request', logging.INFO)
        return _answer(True, 'disarmed: commands are refused, the controllers hold')

    def stop(self):
        """Cancel the running goals; the controllers hold where they are. Works armed or not.

        Every call is counted (`stops` of /safety): a skill that makes a move in several steps reads it between two steps, because
        a stop that lands when no goal runs cancels nothing and the robot stays armed."""
        with self._lock:
            self._stops += 1
        failed = self._cancel_goals()
        if failed:
            return _answer(False, 'cancel failed: %s (use the remote E-STOP)' % failed)
        return _answer(True, 'stopped: the running goals are cancelled, the controllers hold')

    def cancel(self):
        """The /cancel route of the skills' client: the same as stop(), as a Result."""
        reply = self.stop()
        return Result.make('succeeded' if reply['success'] else 'aborted', reply['message'],
                           code=None if reply['success'] else 'hw_fault', device=DEVICE)

    def cancel_command(self, command_id):
        """A cancel with the id of one command: this service stops everything, the safer reading."""
        return self.cancel()

    def estop(self):
        """Software emergency stop: disarm, cancel, latch (saved in a file) until clear_estop()."""
        with self._lock:
            self._estopped, self._armed = True, False
            self._note = 'emergency stop latched'
        saved = self._latch.save()
        failed = self._cancel_goals()
        LOG.warning('ESTOP latched')
        tail = ''.join(' ' + part for part in (saved, failed) if part)
        return Result.make('succeeded', 'emergency stop latched; the robot is disarmed%s' % tail, device=DEVICE)

    def clear_estop(self):
        """Release the latch (never automatic). The robot stays disarmed: arm it on purpose."""
        removed = self._latch.remove()
        if removed:  # the file stays, so the stop stays
            return Result.make('rejected', 'the emergency stop stays latched: %s' % removed, code='software',
                               device=DEVICE)
        with self._lock:
            self._estopped, self._note = False, 'emergency stop cleared; the robot is still disarmed'
        return Result.make('succeeded', 'emergency stop cleared; the robot is still disarmed', device=DEVICE)

    def safety(self):
        """The body of GET /safety."""
        self.check_watchdog()
        with self._lock:
            sample = self.link.sample()
            age = None if sample is None else round(self.link.now() - sample.stamp, 3)
            return {'armed': self._armed, 'estopped': self._estopped, 'stale': self._reading()[0] is None, 'stops': self._stops,
                    'link': 'ok' if self.link.connected() else 'down',
                    'step_limit_rad': self.config.step_rad, 'step_limit_m': self.config.step_m,
                    'max_speed_rad_s': self.config.max_speed_rad_s, 'max_speed_m_s': self.config.max_speed_m_s,
                    'stale_after_s': self.config.stale_s, 'state_age_s': age, 'message': self._note}

    # ----- the base: moves, stop, state and the lidar scan (the work is base_drive.py's) -----
    def base_move(self, params):
        """POST /base/move: one velocity with a duration, to its end; a Result like the arm commands'."""
        started = self.link.now()
        result = self.base.move(params)
        LOG.info('base/move status=%s code=%s took=%.2fs%s', result.status, result.code or '-', self.link.now() - started,
                 '' if result.ok else ' msg=%r' % result.msg)
        return result

    def base_stop(self):
        """POST /base/stop: stop the base now (armed or not); a running move answers `canceled`."""
        self.base.halt()
        return _answer(True, 'the base is stopped: a running move is ended and its command is dropped')

    def base_state(self):
        """GET /base/state: pose, velocity, limits, the last limit that held the base back, the nearest return of the lidar."""
        self._require_base()
        try:
            state = self.base.state()
        except LinkError as err:
            raise HttpError(503, 'the base cannot be read: %s' % err) from err
        return dict(state, armed=self._armed, estopped=self._estopped)

    def base_scan(self):
        """GET /scan: the merged lidar scan in base_link (the fields of sensor_msgs/LaserScan)."""
        self._require_base()
        try:
            scan = self.link.scan()
        except LinkError as err:
            raise HttpError(503, 'the lidar cannot be read: %s' % err) from err
        if scan is None:
            raise HttpError(503, 'no lidar scan has arrived yet')
        return scan.to_dict()

    def _require_base(self):
        if not self.link.has_base():
            raise HttpError(501, 'unsupported: this link has no base and no lidar')

    # ----- reads -----
    def state(self):
        """GET /state: the measured joints and the grippers as widths; 503 when there is no fresh state."""
        sample, why = self._reading()
        if sample is None:
            raise HttpError(503, why)
        fingers = self.profile.finger_arms()
        joints = {name: sample.positions[name] for name in self.profile.joints if name not in fingers}
        gripper = {}
        with self._lock:
            for arm, mapping in self.profile.grippers.items():
                entry = {'width': mapping.width_of(sample.positions[mapping.joint])}
                resting = not any(mapping.joint in item.joints for item in self._running.values())
                if resting and mapping.joint in self._commanded:  # the evidence of a gripper that holds something
                    entry['commanded_width'] = mapping.width_of(self._commanded[mapping.joint])
                gripper[arm] = entry
        return {'t': self.link.now(), 'joints': joints, 'base': None, 'gripper': gripper}

    def tool_pose(self, arm):
        """The tool pose of one arm from the kinematic model and the measured joints."""
        if self.kinematics is None:
            raise HttpError(501, 'no kinematic model is loaded: the tool pose is not provided')
        if arm not in self.profile.arms:
            raise HttpError(400, 'unknown arm %r (known: %s)' % (arm, ', '.join(sorted(self.profile.arms))))
        sample, why = self._reading()
        if sample is None:
            raise HttpError(503, why)
        pose = self.kinematics.tool_pose(arm, dict(sample.positions))
        return {'arm': arm, 'frame': FRAME, 'position': [float(v) for v in pose.position],
                'quaternion': [float(v) for v in pose.quaternion]}

    def health(self):
        sample, why = self._reading()
        served = self.link.sim_world() is not None  # a sim link has cameras; the robot's service has none yet
        unsupported = [name for name in NOT_SERVED if not (served and name == 'camera')]
        unsupported += [] if self.kinematics else ['joints/move_linear']
        return {'ok': sample is not None and self.link.connected(), 'mode': 'real', 'unsupported': unsupported,
                'estop': self._estopped, 'armed': self._armed, 'msg': why}

    def capabilities(self):
        joints = ['move'] + (['move_linear'] if self.kinematics else [])
        provides = {'joints': joints, 'gripper': ['move'] if self.profile.grippers else []}
        world = self.link.sim_world()
        if world is not None:
            provides['camera'] = world.camera_names()
        return {'backend': self.name, 'robot': self.profile.name, 'mode': 'real', 'provides': provides}

    def camera_frame(self, name):
        """The newest picture of a camera of the sim's world (KeyError: unknown camera, so a 404); 501 on the robot."""
        world = self.link.sim_world()
        if world is None:
            raise HttpError(501, UNSUPPORTED_SCENE)
        return world.frame(name)

    def camera_png(self, name):
        """The same picture as a PNG."""
        return png.encode(self.camera_frame(name))

    def lidar_scan(self, name):
        raise KeyError(name)  # no lidar on this service: the route answers 404

    def occupancy_map(self):
        raise KeyError('map')

    # ----- commands -----
    def command_as(self, command_id, capability, command, params, caller=''):
        return self.command(capability, command, params, caller)

    def command(self, capability, command, params, caller=''):
        """Run one command to its end. Never raises: every failure is a Result."""
        started = self.link.now()
        try:
            result = self._dispatch(capability, command, params)
        except planning.Rejection as err:
            result = Result.make('rejected', str(err), code=err.code, device=DEVICE)
        except Exception as err:  # noqa: BLE001  (a bug is a failed command, and the robot is told to hold)
            LOG.exception('command %s/%s', capability, command)
            self._cancel_goals()
            result = Result.make('aborted', 'internal error: %r' % (err,), code='software', device=DEVICE)
        LOG.info('cmd caller=%s %s/%s status=%s code=%s took=%.2fs%s', caller or '-', capability, command,
                 result.status, result.code or '-', self.link.now() - started,
                 '' if result.ok else ' msg=%r' % result.msg)
        return result

    def _dispatch(self, capability, command, params):
        if not isinstance(params, dict):
            raise planning.Rejection('software', 'params must be an object')
        key = (capability, command)
        if key == ('joints', 'move_linear') and self.kinematics is None:
            return self._unsupported('no kinematic model is loaded: a straight line is not provided')
        if key not in (('joints', 'move'), ('joints', 'move_linear'), ('gripper', 'move')):
            return self._unsupported('%s/%s is not provided by the real robot service' % key)
        refusal = self._refusal()
        if refusal:
            return refusal
        scale = planning.speed_scale(params)
        current = self._current()
        if key == ('joints', 'move'):
            plan = planning.plan_joints(self.profile, self.config, current, params.get('targets'), scale)
        elif key == ('gripper', 'move'):
            self._check_gripper_may_move()
            plan = planning.plan_gripper(self.profile, self.config, current, params.get('name'), params.get('width'),
                                         scale)
        else:
            plan = self._line_plan(current, params, scale)
        plan.start = self._start_of(plan, current)
        self._ask_guard(plan)
        with self._lock:
            stopped = self._stopped_since(params.get('after_stops'))
            if stopped:  # a Stop landed after the skill's last look: this step must not start
                return stopped
            plan.stops = self._stops  # a Stop that lands during the step shows in the next count
        return self._execute(plan)

    def _ask_guard(self, plan):
        """Rejection (rejected / unreachable) when the shadow says the joint target self-collides; a gripper move is not asked."""
        why = self.command_guard([plan.expected]) if self.command_guard and not plan.gripper else ''
        if why:
            raise planning.Rejection('unreachable', why)

    def _stopped_since(self, after_stops):
        """A canceled Result when the stop count is not `after_stops` (a skill's earlier step began at that count), else None.

        The skill reads /safety between two steps, but a Stop can land after that read and before this step starts; the
        count it sends here is checked under the same lock that stamps the step, so no Stop can slip in between."""
        if after_stops is None:
            return None
        if isinstance(after_stops, bool) or not isinstance(after_stops, int):
            raise planning.Rejection('software', 'after_stops must be an integer (the stop count of the move\'s first step)')
        if after_stops == self._stops:
            return None
        return Result.make('canceled', 'cancelled: the Stop button was pressed since this move began, the step was not sent',
                           code='cancelled', device=DEVICE)

    @staticmethod
    def _start_of(plan, current):
        """Where a move began: {joint: value}, a gripper {arm: width}. A clipped reply carries it (see _clipped_data)."""
        if plan.gripper:
            return {plan.gripper['arm']: plan.gripper['before_width']}
        return {name: current[name] for name in plan.expected}

    def _clipped_data(self, plan):
        """The `data` of a reply that was cut to the step limit: where the move began and the stops seen when it began.

        A skill that goes on in steps says how far a stopped move got from `start`, and compares `stops` with the service's
        /safety before each step: a Stop that lands during or between steps cancels nothing more, and only the count shows it."""
        return {'clipped': True, 'start': dict(plan.start), 'stops': plan.stops}

    def _check_gripper_may_move(self):
        """Rejection when the robot's own hardware would be driven to finger angles that nobody measured.

        The step and speed caps are `assumed` too, but they only make a move smaller or slower; a finger angle is where the
        gripper GOES, so an assumed one needs the profile's `allow_assumed_limits: true` (as robot_body's hardware backend
        does for an assumed limit). A sim link has no hardware to hurt and is not asked."""
        profile = self.profile
        if self.link.HARDWARE and profile.grippers and profile.gripper_assumed and not profile.allow_assumed_limits:
            raise planning.Rejection('software', 'refused: the gripper angles of profile %s are assumed (URDF limits, not measured '
                                     'on the robot), and a real gripper is not driven to an assumed angle. Measure them and '
                                     'state them as sourced, or set allow_assumed_limits: true in the profile' % profile.name)

    def _line_plan(self, current, params, scale):
        try:
            return planning.plan_line(self.profile, self.config, self.kinematics, current, params.get('arm'),
                                      params.get('position'), params.get('quaternion'), scale)
        except Unreachable as err:
            raise planning.Rejection('unreachable', str(err)) from err

    @staticmethod
    def _unsupported(message):
        return Result.make('unsupported', message, device=DEVICE)

    def _refusal(self):
        """The Result that refuses a command now (e-stopped, disarmed), else None."""
        with self._lock:
            if self._estopped:
                return Result.make('estopped', 'the emergency stop is latched: no motion until it is cleared',
                                   device=DEVICE)
            self.check_watchdog()
            if not self._armed:
                return Result.make('rejected', 'disarmed (%s): arm the robot first (robot_arm, POST /arm)'
                                   % self._note, code='software', device=DEVICE)
        return None

    def _current(self):
        """The measured state {joint: position} that a plan starts from."""
        sample, why = self._reading()
        if sample is None:
            raise planning.Rejection('software', why)
        return dict(sample.positions)

    # ----- running a plan -----
    def _execute(self, plan):
        """Send the plan's goals, wait for them under the watchdog, and judge the MEASURED result."""
        sent = self._send(plan)
        if isinstance(sent, Result):
            return sent
        try:
            outcomes, timed_out = self._wait(sent, plan)
            return self._judge(plan, outcomes, timed_out)
        finally:
            with self._lock:
                for controller in sent:
                    self._running.pop(controller, None)

    def _send(self, plan):
        """{controller: goal} of the sent goals, or the Result that says why nothing runs."""
        with self._lock:
            refusal = self._refusal()  # again, under the lock that sending holds: no arm/disarm in between
            if refusal:
                return refusal
            busy = sorted(controller for controller in plan.goals if controller in self._running)
            if busy:
                return Result.make('busy', 'still moving: %s' % ', '.join(busy), device=DEVICE)
            sent = {}
            try:
                for controller, (joints, points) in plan.goals.items():
                    goal = self.link.send_trajectory(controller, joints, points)
                    self._running[controller] = _Running(goal, set(joints))
                    sent[controller] = goal
            except LinkError as err:
                for goal in sent.values():
                    goal.cancel()
                for controller in sent:
                    self._running.pop(controller, None)
                return Result.make('aborted', 'the goal could not be sent: %s' % err, code='hw_fault', device=DEVICE)
            if plan.gripper:
                self._commanded[plan.gripper['finger']] = plan.expected[plan.gripper['finger']]
            return sent

    def _wait(self, sent, plan):
        """({controller: GoalOutcome}, timed_out); the watchdog and the deadline are looked at while waiting."""
        deadline = self.link.now() + plan.duration_s * self.config.deadline_factor + self.config.deadline_margin_s
        outcomes, timed_out = {}, False
        while len(outcomes) < len(sent):
            for controller, goal in sent.items():
                if controller not in outcomes:
                    outcome = goal.wait(self.config.poll_s)
                    if outcome is not None:
                        outcomes[controller] = outcome
            if len(outcomes) < len(sent):
                self.check_watchdog()  # a stale state cancels the goals: they then end as canceled
                if not timed_out and self.link.now() > deadline:
                    timed_out = True
                    self._cancel_goals()
                if timed_out and self.link.now() > deadline + CANCEL_GRACE_S:  # a cancel nobody answers
                    for controller in sent.keys() - outcomes.keys():
                        outcomes[controller] = GoalOutcome(CANCELED, 'the cancel was not answered')
        return outcomes, timed_out

    def _judge(self, plan, outcomes, timed_out):
        """The Result of a move from how the goals ended and where the joints are."""
        states = {outcome.status for outcome in outcomes.values()}
        if self._estopped:
            return Result.make('estopped', 'the emergency stop was pressed during the move', device=DEVICE)
        if timed_out:
            return Result.make('timeout', 'the move did not end in time; cancelled (%.1f s planned)'
                               % plan.duration_s, device=DEVICE, final=self._measured(plan.expected))
        if CANCELED in states:
            why = '' if self._armed else ' (%s)' % self._note  # a disarm or the watchdog says why
            return Result.make('canceled', 'cancelled' + why, device=DEVICE, final=self._measured(plan.expected))
        if REJECTED in states:
            return Result.make('aborted', 'the controller refused the goal', code='hw_fault', device=DEVICE,
                               final=self._measured(plan.expected))
        measured = self._settle(plan.expected, states == {SUCCEEDED})
        if plan.gripper:
            return self._judge_gripper(plan, measured)
        if ABORTED in states:
            message = '; '.join(sorted(o.message for o in outcomes.values() if o.status == ABORTED and o.message))
            return Result.make('aborted', 'the controller aborted the move%s' % (': ' + message if message else ''),
                               code='blocked', device=DEVICE, final=measured)
        missed = self._missed(plan.expected, measured)
        if missed:
            return Result.make('aborted', 'target not reached: %s' % missed, code='blocked', device=DEVICE,
                               final=measured)
        if plan.note:
            return Result.make('aborted', plan.note, code='software', device=DEVICE, final=measured,
                               data=self._clipped_data(plan))
        return Result.make('succeeded', 'at the target', device=DEVICE, final=measured)

    def _judge_gripper(self, plan, measured):
        """A gripper move is judged on the measured finger: arrived, stopped on something (a close), or not moved."""
        detail, mapping = plan.gripper, self.profile.grippers[plan.gripper['arm']]
        if not measured:
            return Result.make('aborted', 'the gripper position is not known', code='hw_fault', device=DEVICE)
        final = {detail['arm']: mapping.width_of(measured[detail['finger']])}
        if not self._missed(plan.expected, measured):
            if plan.note:  # arrived at the clipped step: the asked opening is NOT reached, never a false success
                return Result.make('aborted', plan.note, code='software', device=DEVICE, final=final,
                                   data=self._clipped_data(plan))
            return Result.make('succeeded', 'at the target', device=DEVICE, final=final)
        moved = detail['before_width'] - final[detail['arm']]
        if detail['closing'] and moved >= self.config.grip_motion_m:
            return Result.make('succeeded', 'holding something', device=DEVICE, final=final, data={'blocked': True})
        return Result.make('aborted', 'target not reached', code='blocked', device=DEVICE, final=final)

    # ----- measuring -----
    def _measured(self, expected):
        """{joint: position} of the joints named in `expected` from a fresh reading; {} when there is none."""
        sample, _ = self._reading()
        return {} if sample is None else {name: sample.positions[name] for name in expected}

    def _missed(self, expected, measured):
        """The sentence of the first joint that is not within its tolerance of the target, else ''."""
        for name, target in expected.items():
            if name not in measured:
                return '%s: no reading' % name
            tolerance = self.config.tolerance_m if self.profile.joints[name].kind == 'prismatic' \
                else self.config.tolerance_rad
            if abs(measured[name] - target) > tolerance:
                return '%s is at %.4f, wanted %.4f' % (name, measured[name], target)
        return ''

    def _settle(self, expected, wait):
        """The measured joints once they are within tolerance or have stopped changing (at most settle_s)."""
        deadline, steady_since, last = self.link.now() + self.config.settle_s, None, None
        while True:
            measured = self._measured(expected)
            if measured and not self._missed(expected, measured):
                return measured
            now = self.link.now()
            if measured and last and max(abs(measured[n] - last[n]) for n in measured) < STEADY_RAD:
                steady_since = now if steady_since is None else steady_since
            else:
                steady_since = None
            if not wait or now >= deadline or (steady_since is not None and now - steady_since >= STEADY_S):
                return measured
            last = measured
            self._stop_watch.wait(self.config.poll_s)


def _answer(success, message):
    """The body of the safety routes."""
    return {'success': success, 'message': message}
