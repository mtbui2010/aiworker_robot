"""BaseDrive: driving the base through the real motion service, under the same safety as the arms.

RealApi owns one (api.py). A move is a velocity with a duration (base.py): this class checks it, clips it to the caps and SAYS
so, then keeps the link fed with short commands (none longer than the watchdog) while it looks, every `poll_s`, at
  - the stop flags (stop, disarm, e-stop and the watchdog of the arms all call `halt()`),
  - the lidar (something closer than `stop_distance_m` in the direction of motion, the whole scan for a turn; no fresh scan = no motion),
  - the link (a collision of the sim body, a failed send).
Whatever ends the move, the base is told to stop. The reply is a Result like the arm commands': `succeeded` only when the
whole asked command ran inside the caps, `aborted` with a code (`software` for a clipped one, `blocked` for the lidar or a
collision, `hw_fault`), `canceled` for a stop or a disarm, `estopped` for the e-stop latch, `rejected` for a bad request.
"""
import logging
import math
import threading
from typing import NamedTuple

from robot_body.unified.result import Result

from .base import clip_velocity, nearest_ahead, nearest_return, wrap
from .link import LinkError
from .plan import Rejection, number

LOG = logging.getLogger('aiworker_robot.real')
DEVICE = 'real'  # the `device` of every Result
KEYS = ('vx', 'vy', 'wz', 'duration_s')  # the parameters of a move; anything else is a typo and is refused


class Prepared(NamedTuple):
    """A request after the caps: what runs, what was asked and every cut."""

    vx: float
    vy: float
    wz: float
    duration_s: float
    notes: tuple
    asked: dict


class BaseDrive:
    """`refusal()` is the api's: the Result that refuses motion now (e-stopped, disarmed), else None."""

    def __init__(self, link, config, refusal, why_halted):
        self.link, self.config, self._refusal, self._why_halted = link, config, refusal, why_halted
        self._lock = threading.Lock()
        self._moving = False
        self._halts = 0  # counts halt() calls: a move that sees a newer number than its own was stopped
        self._wake = threading.Event()  # set by halt(), so that a running move looks at once
        self.last_limit = None  # {'kind', 'detail', 't'} of what last held the base back; None when nothing did

    # ----- stopping -----
    def halt(self):
        """End the move that runs (it answers `canceled` or `estopped`) and stop the base. Safe when nothing runs."""
        with self._lock:
            self._halts += 1
        self._wake.set()
        self.stop_link()

    def stop_link(self):
        """Tell the link to stop the base; a link that cannot is logged, the command expires by itself anyway."""
        try:
            self.link.stop_base()
        except LinkError as err:
            LOG.error('stop_base: %s', err)

    # ----- one move -----
    def prepare(self, params):
        """The request checked and held inside the caps (Rejection for a bad one); the cuts are in `notes`."""
        unknown = sorted(set(params) - set(KEYS))
        if unknown:
            raise Rejection('software', 'unknown parameter(s) %s (known: %s)' % (', '.join(unknown), ', '.join(KEYS)))
        if 'duration_s' not in params:
            raise Rejection('software', 'duration_s is required: a base command is a velocity with a duration')
        asked = {key: number(params.get(key, 0.0), key) for key in KEYS}
        if asked['duration_s'] <= 0:
            raise Rejection('software', 'duration_s must be above 0')
        if not any(asked[key] for key in ('vx', 'vy', 'wz')):
            raise Rejection('software', 'no velocity asked: vx, vy and wz are all 0 (to stop use POST /base/stop)')
        clipped = clip_velocity(self.config, asked['vx'], asked['vy'], asked['wz'])
        notes, duration = list(clipped.notes), asked['duration_s']
        if duration > self.config.max_duration_s:
            notes.append('duration %.2f s cut to the cap %.2f s' % (duration, self.config.max_duration_s))
            duration = self.config.max_duration_s
        return Prepared(clipped.vx, clipped.vy, clipped.wz, duration, tuple(notes), asked)

    def move(self, params):
        """Run one move to its end; never raises: every failure is a Result."""
        if not self.link.has_base():
            return Result.make('unsupported', 'this link has no base', device=DEVICE)
        try:
            if not isinstance(params, dict):
                raise Rejection('software', 'params must be an object')
            plan = self.prepare(params)
        except Rejection as err:
            return Result.make('rejected', str(err), code=err.code, device=DEVICE)
        refusal = self._refusal()
        if refusal:
            return refusal
        with self._lock:
            if self._moving:
                return Result.make('busy', 'the base is still moving', device=DEVICE)
            self._moving, generation = True, self._halts
        self._wake.clear()
        try:
            return self._run(plan, generation)
        finally:
            with self._lock:
                self._moving = False
            self.stop_link()

    def _run(self, plan, generation):
        """Feed the link until the duration is over or something ends the move; the Result."""
        start = None
        try:
            start = self.link.base_pose()
            ended = self._check(generation, plan)
            deadline = self.link.now() + plan.duration_s
            while ended is None and self.link.now() < deadline:
                # a short command, renewed: if this loop dies the link's own duration stops the base within the watchdog time
                self.link.send_base_velocity(plan.vx, plan.vy, plan.wz, min(self.config.watchdog_s, deadline - self.link.now()))
                self._wake.wait(self.config.poll_s)
                ended = self._check(generation, plan)
        except LinkError as err:
            ended = ('aborted', 'hw_fault', 'the base link failed: %s' % err, {})
        self.stop_link()
        return self._result(plan, start, ended)

    def _check(self, generation, plan):
        """(status, code, message, data) of what ends the move now, else None."""
        if generation != self._halts:
            return self._ended_by_halt()
        refusal = self._refusal()  # also runs the arms' watchdog: a stale joint state disarms here
        if refusal:  # disarmed or e-stopped while it ran (also by the arms' watchdog above)
            return ('estopped', 'estop', refusal.msg, {}) if refusal.status == 'estopped' else ('canceled', 'cancelled', refusal.msg, {})
        scan = self.link.scan()
        if scan is None or self.link.now() - scan.stamp > self.config.scan_stale_s:
            self._note_limit('scan', 'no fresh lidar scan')
            return ('aborted', 'hw_fault', 'no fresh lidar scan: the base does not move blind', {})
        distance, bearing = nearest_ahead(self.config, scan, plan.vx, plan.vy, plan.wz)
        if distance is not None and distance < self.config.stop_distance_m:
            detail = 'something at %.2f m (bearing %+.0f deg) is closer than %.2f m' % (
                distance, math.degrees(bearing), self.config.stop_distance_m)
            self._note_limit('obstacle', detail)
            return ('aborted', 'blocked', 'lidar stop: ' + detail, {'obstacle_m': round(distance, 3)})
        state = self.link.base_pose()
        if state is not None and state.blocked:
            self._note_limit('collision', state.blocked)
            return ('aborted', 'blocked', 'the base ' + state.blocked, {})
        return None

    def _ended_by_halt(self):
        """The ending of a move that was stopped: the e-stop says so, anything else is a cancel with the api's reason."""
        refusal = self._refusal()
        if refusal and refusal.status == 'estopped':
            return ('estopped', 'estop', refusal.msg, {})
        self._note_limit('stopped', self._why_halted())
        return ('canceled', 'cancelled', 'cancelled (%s)' % self._why_halted(), {})

    def _result(self, plan, start, ended):
        """The Result of a finished move from where the base is now."""
        status, code, message, data = ended or ('succeeded', '', '', {})
        end = self._pose_or_none()
        moved = _moved(start, end) if start is not None and end is not None else {}
        detail = dict(data, asked=plan.asked, applied={'vx': plan.vx, 'vy': plan.vy, 'wz': plan.wz, 'duration_s': plan.duration_s},
                      clipped=bool(plan.notes), moved=moved)
        if plan.notes:
            self._note_limit('speed', '; '.join(plan.notes))
            detail['notes'] = list(plan.notes)
        final = {} if end is None else {'x': end.x, 'y': end.y, 'yaw': end.yaw}
        if status == 'succeeded' and plan.notes:  # it ran, but not what was asked: never a false success (as an arm step clip)
            return Result.make('aborted', 'the base moved at the capped command, not the asked one: %s' % '; '.join(plan.notes),
                               code='software', final=final, device=DEVICE, data=detail)
        if status == 'succeeded':
            message = 'moved %s' % _describe(moved)
        elif plan.notes and status != 'succeeded':
            message += ' (also cut: %s)' % '; '.join(plan.notes)
        return Result.make(status, message, code=code or None, final=final, device=DEVICE, data=detail)

    def _pose_or_none(self):
        try:
            return self.link.base_pose()
        except LinkError:
            return None

    def _note_limit(self, kind, detail):
        self.last_limit = {'kind': kind, 'detail': detail, 't': self.link.now()}

    # ----- reads -----
    def state(self):
        """The body of GET /base/state without the arm's flags (the api adds `armed` and `estopped`)."""
        pose = self.link.base_pose()
        if pose is None:  # a real link answers None until its first /odom message: say so, as the other routes without data do
            raise LinkError('no odometry has arrived yet (is the base driver publishing /odom?)')
        scan = self.link.scan()
        near, bearing = nearest_return(scan) if scan is not None else (None, None)
        config = self.config
        return {'pose': {'x': pose.x, 'y': pose.y, 'yaw': pose.yaw},
                'velocity': {'vx': pose.vx, 'vy': pose.vy, 'wz': pose.wz},
                'moving': self._moving or any((pose.vx, pose.vy, pose.wz)), 'blocked': pose.blocked,
                'last_limit': self.last_limit,
                'nearest_obstacle': None if near is None else {'distance_m': round(near, 3), 'bearing_rad': round(bearing, 4)},
                'scan_age_s': None if scan is None else round(self.link.now() - scan.stamp, 3),
                'limits': {'max_linear_m_s': config.max_linear_m_s, 'max_angular_rad_s': config.max_angular_rad_s,
                           'watchdog_s': config.watchdog_s, 'stop_distance_m': config.stop_distance_m,
                           'cone_rad': config.cone_rad, 'max_duration_s': config.max_duration_s}}


def _moved(start, end):
    """{dx, dy, dyaw} the base moved, in the frame it had at the start (dx forward, dy left, dyaw turned left)."""
    wx, wy = end.x - start.x, end.y - start.y
    cos, sin = math.cos(start.yaw), math.sin(start.yaw)
    return {'dx': round(wx * cos + wy * sin, 4), 'dy': round(-wx * sin + wy * cos, 4), 'dyaw': round(wrap(end.yaw - start.yaw), 4)}


def _describe(moved):
    """A short sentence of what the base measured itself to have moved."""
    if not moved:
        return 'the base moved (the odometry was not readable)'
    return '%.3f m forward, %.3f m left, %.3f rad turned' % (moved['dx'], moved['dy'], moved['dyaw'])
