"""The numbers and pure rules of the safety layer: step clip, speed limit, duration. No I/O, no clock.

Every default is the contract's (CONTRACT_real.md) or `assumed`, and every one can be changed at start
(`python -m aiworker_robot.real --help`). A bad value (zero, negative, nan, inf) stops the start: a limit of
nan would switch the clip off without a word.
"""
import math
from dataclasses import dataclass, fields


class SafetyConfigError(ValueError):
    """A safety number that is not a finite positive number."""


@dataclass(frozen=True)
class SafetyConfig:
    """What the service may do; all positive and finite."""

    step_rad: float = 0.1  # largest change of one joint per command, rad (contract default)
    step_m: float = 0.02  # largest change of the lift per command, m (contract default)
    max_speed_rad_s: float = 0.3  # joint speed the trajectory is timed with, rad/s (contract default)
    max_speed_m_s: float = 0.03  # lift speed the trajectory is timed with, m/s (assumed: slower than a joint)
    stale_s: float = 1.0  # a joint state older than this disarms (contract default)
    min_duration_s: float = 0.5  # a trajectory is never shorter than this (assumed: no jerk on a tiny move)
    settle_s: float = 2.0  # after the controller says "done" the measured state may still need this long
    deadline_factor: float = 2.0  # a move may take this many times its planned time ...
    deadline_margin_s: float = 5.0  # ... plus this long before it is cancelled as a timeout
    tolerance_rad: float = 0.02  # a joint within this of its target has arrived (assumed)
    tolerance_m: float = 0.005  # the lift within this of its target has arrived (assumed)
    grip_motion_m: float = 0.001  # a close that moved this much and stopped short holds something (sim rule)
    poll_s: float = 0.05  # how often a running move looks at the cancel flag, the clock and the state
    profile_cap_scale: float = 1.0  # the profile's own max_step / max_velocity are multiplied by this (a fast SIM raises it; 1 = as written)

    def __post_init__(self):
        for field in fields(self):
            value = getattr(self, field.name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) \
                    or value <= 0:
                raise SafetyConfigError('%s must be a finite number above 0, got %r' % (field.name, value))


def unit_of(kind):
    """The unit of a joint kind: rad for a revolute joint, m for a prismatic one."""
    return 'm' if kind == 'prismatic' else 'rad'


def step_limit(config, kind, profile_max=None):
    """The per-command step of a joint kind: our configured step, or the profile's `max_step` if that is smaller."""
    cap = config.step_m if kind == 'prismatic' else config.step_rad
    return min(cap, profile_max * config.profile_cap_scale) if profile_max else cap


def speed_limit(config, kind, profile_max=None):
    """The speed a joint kind is timed with: our cap, or the profile's if that is slower."""
    cap = config.max_speed_m_s if kind == 'prismatic' else config.max_speed_rad_s
    return min(cap, profile_max * config.profile_cap_scale) if profile_max else cap


def step_scale(deltas, steps):
    """The factor (0, 1] that brings every |delta| inside its step with the direction kept.

    `deltas` and `steps` are {joint: value}; a joint within its step needs no scale."""
    worst = max((abs(delta) / steps[name] for name, delta in deltas.items()), default=0.0)
    return 1.0 if worst <= 1.0 else 1.0 / worst


def duration_s(deltas, speeds, config):
    """Seconds a move takes at the joints' speeds, never below the minimum."""
    slowest = max((abs(delta) / speeds[name] for name, delta in deltas.items()), default=0.0)
    return max(slowest, config.min_duration_s)
