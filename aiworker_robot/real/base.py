"""The rules and data of the base (swerve, omnidirectional): speed caps, the lidar stop, the scan and the odometry.

Pure: no link, no clock, no HTTP. The numbers are the profile's (`hardware_facts.base.limits` of profile/ffw_sg2.yaml, all
`assumed`: the owner's decision, not measured on the robot); the defaults below are the same numbers, so that a profile
without those facts (a test fixture) still has a safe base. A bad value (zero, negative, nan, inf) stops the start.

A base command is a VELOCITY WITH A DURATION, never a latch: vx (forward), vy (left), wz (turn left), all in the base
frame, valid for `duration_s` seconds and then the base stops by itself. The service keeps a running move alive by
sending short commands (renewed every `poll_s`, none longer than `watchdog_s`), so a service that hangs stops the base.
"""
import math
from dataclasses import dataclass, fields
from typing import NamedTuple

FRAME = 'base_link'  # the frame of the scan, of the pose and of the velocities
SCAN_ANGLE_MIN = -math.pi  # the merged scan of the robot (dual_laser_merger) starts here ...
SCAN_INCREMENT = 0.006544985  # ... in steps of 0.375 deg: 960 rays for the full circle
SCAN_COUNT = 960  # a FIXED number of rays (slam_toolbox needs a constant size)
SCAN_RANGE_MIN = 0.05  # m, the merger's own range
SCAN_RANGE_MAX = 20.0  # m; a ray that hit nothing carries this value
ROUNDING = 1e-9  # a speed within this fraction of its cap is the cap (float rounding of a skill that drives AT the cap), not a cut


class BaseConfigError(ValueError):
    """A base number that is not a finite positive number."""


@dataclass(frozen=True)
class BaseConfig:
    """What the base may do; all positive and finite."""

    max_linear_m_s: float = 0.1  # largest speed over the ground (assumed, owner decision)
    max_angular_rad_s: float = 0.2  # largest turn rate (assumed, owner decision)
    watchdog_s: float = 0.3  # no new command for this long stops the base (assumed, owner decision)
    stop_distance_m: float = 0.4  # something closer than this in the direction of motion stops it (assumed)
    cone_rad: float = math.radians(60.0)  # half width of the sector "in the direction of motion" (assumed)
    max_duration_s: float = 5.0  # one command runs at most this long (assumed)
    poll_s: float = 0.05  # a running move looks at the scan and the stop flags, and renews its command, this often
    scan_stale_s: float = 1.0  # a scan older than this is no scan: the base does not move blind (assumed)

    def __post_init__(self):
        for field in fields(self):
            value = getattr(self, field.name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
                raise BaseConfigError('%s must be a finite number above 0, got %r' % (field.name, value))
        if self.poll_s >= self.watchdog_s:  # a renewal that comes late would let the watchdog fire in a healthy move
            raise BaseConfigError('poll_s (%g) must be below watchdog_s (%g)' % (self.poll_s, self.watchdog_s))

    @classmethod
    def from_facts(cls, facts):
        """The config of a profile's `base.limits` facts {name: value}; a missing fact keeps the default."""
        known = {'max_linear_m_s', 'max_angular_rad_s', 'watchdog_s', 'stop_distance_m'}
        return cls(**{name: value for name, value in dict(facts or {}).items() if name in known})


class Clipped(NamedTuple):
    """A velocity held inside the caps, and what was cut (empty = nothing)."""

    vx: float
    vy: float
    wz: float
    notes: tuple


def clip_velocity(config, vx, vy, wz):
    """The velocity inside the caps with its direction kept (a cut linear speed scales vx and vy together).

    Never silent: every cut is a sentence in `notes`."""
    notes = []
    linear = math.hypot(vx, vy)
    if linear > config.max_linear_m_s * (1.0 + ROUNDING):
        scale = config.max_linear_m_s / linear
        notes.append('linear speed %.3f m/s cut to the cap %.3f m/s' % (linear, config.max_linear_m_s))
        vx, vy = vx * scale, vy * scale
    if abs(wz) > config.max_angular_rad_s * (1.0 + ROUNDING):
        notes.append('turn rate %.3f rad/s cut to the cap %.3f rad/s' % (abs(wz), config.max_angular_rad_s))
        wz = math.copysign(config.max_angular_rad_s, wz)
    return Clipped(vx, vy, wz, tuple(notes))


@dataclass(frozen=True)
class BaseState:
    """The base as the link reports it: the odometry pose (m, rad, from where the link started), the velocity it applies now."""

    x: float
    y: float
    yaw: float
    vx: float
    vy: float
    wz: float
    stamp: float  # on the link's clock
    blocked: str = ''  # not empty: the last motion ended against something (a collision in the sim), and what

    def to_dict(self):
        return {'x': self.x, 'y': self.y, 'yaw': self.yaw, 'vx': self.vx, 'vy': self.vy, 'wz': self.wz}


@dataclass(frozen=True)
class BaseScan:
    """One merged sweep in base_link (what the robot's `/scan` carries): ranges from the base origin, one per angle."""

    ranges: tuple  # m; range_max = nothing hit
    stamp: float  # on the link's clock
    angle_min: float = SCAN_ANGLE_MIN
    angle_increment: float = SCAN_INCREMENT
    range_min: float = SCAN_RANGE_MIN
    range_max: float = SCAN_RANGE_MAX
    frame: str = FRAME

    def angle_of(self, index):
        """The bearing (rad, left positive, 0 = straight ahead) of ray `index`."""
        return self.angle_min + index * self.angle_increment

    def hits(self):
        """[(bearing, range)] of the rays that returned something between range_min and range_max."""
        return [(self.angle_of(i), r) for i, r in enumerate(self.ranges) if self.range_min <= r < self.range_max]

    def to_dict(self):
        """The body of GET /scan (the fields of sensor_msgs/LaserScan; a ray with no return carries range_max)."""
        return {'frame': self.frame, 'angle_min': self.angle_min,
                'angle_max': self.angle_of(len(self.ranges) - 1), 'angle_increment': self.angle_increment,
                'range_min': self.range_min, 'range_max': self.range_max, 'ranges': list(self.ranges), 't': self.stamp}


def wrap(angle):
    """The angle in (-pi, pi]."""
    return math.atan2(math.sin(angle), math.cos(angle))


def nearest_ahead(config, scan, vx, vy, wz):
    """(distance, bearing) of the nearest return in the direction of motion, or (None, None) when there is none.

    The direction of a translation is atan2(vy, vx) with `cone_rad` on each side; a rotation looks at the WHOLE scan
    (the robot sweeps all around), also when it translates at the same time."""
    hits = scan.hits()
    if wz == 0.0:
        heading = math.atan2(vy, vx)
        hits = [(angle, r) for angle, r in hits if abs(wrap(angle - heading)) <= config.cone_rad]
    return _nearest(hits)


def nearest_return(scan):
    """(distance, bearing) of the nearest return of the whole scan, or (None, None)."""
    return _nearest(scan.hits())


def _nearest(hits):
    if not hits:
        return None, None
    angle, distance = min(hits, key=lambda hit: hit[1])
    return distance, angle


def scan_of_points(points, pose, stamp, count=SCAN_COUNT):
    """A BaseScan of obstacle points [(x, y)] in the odometry frame seen from `pose` (x, y, yaw): the nearest point per ray.

    The simple world of a FakeLink: no walls, only points; a ray is the one whose bearing is nearest to a point's."""
    x, y, yaw = pose
    ranges = [SCAN_RANGE_MAX] * count
    for px, py in points:
        distance = math.hypot(px - x, py - y)
        if not SCAN_RANGE_MIN <= distance < SCAN_RANGE_MAX:
            continue
        bearing = wrap(math.atan2(py - y, px - x) - yaw)
        index = round((bearing - SCAN_ANGLE_MIN) / SCAN_INCREMENT) % count
        ranges[index] = min(ranges[index], distance)
    return BaseScan(tuple(ranges), stamp)
