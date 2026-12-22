"""The guards of the AI Worker's command connections (robot_agent's per-connection `guard` key, connect/guard.py).

A guard runs inside TopicAgent.send, after the emergency-stop gate; a stop path skips it. Both refuse while the motion
service is disarmed, e-stopped, stale or without its link, and neither is a way round Arm.

  vla_arm           the two arm topics `vla_bin` publishes: the side's 8 joints, cut to the joint limits, refused when an
                    arm joint is farther than vla_bin's CONFIG['max_jump'] from where it is; a target is cut to what vla_bin's
                    CONFIG['arm_speed_limit'] covers in one goal of 0.1 s (vla_bin's own cut per tick is smaller)
  joint_trajectory  for connections a user adds: the limits of the robot's profile (joint limits, max_step, max_velocity);
                    a value the profile does not state means that check is off (a warning says so)
"""
import logging
import math
import os
import time

LOG = logging.getLogger('aiworker_robot.guards')
VLA_GUARD = 'vla_arm'
TRAJECTORY_GUARD = 'joint_trajectory'
GOAL_S = 0.1  # the time of one vla_bin goal (its messages); a shorter one is raised to it
SAFETY_EVERY_S = 0.25  # how often the service is asked whether it takes commands (vla_bin's own period)


class Refused(Exception):
    """Nothing is sent; `code` is a short word, the message is for the person."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


class _Gate:
    """Is the motion service armed, not stopped, fresh and linked? A good answer is kept for SAFETY_EVERY_S."""

    def __init__(self):
        self.good_at = None

    def check(self, client):
        now = time.monotonic()
        if self.good_at is not None and now - self.good_at < SAFETY_EVERY_S:
            return
        status = client.fetch('/safety', None, ('armed', 'estopped', 'stale', 'link'))
        problems = [text for bad, text in ((not status['armed'], 'not armed'), (status['estopped'], 'emergency stop'),
                                           (status['stale'], 'joint state is stale'), (status['link'] != 'ok', 'link down'))
                    if bad]
        if problems:
            self.good_at = None
            raise Refused('disarmed', 'the robot does not take commands now: ' + ', '.join(problems))
        self.good_at = now


def _client(agent):
    """The motion client of the agent's node (safe_motion), else one of this process."""
    from .skills._motion_client import motion  # noqa: PLC0415
    return motion(getattr(agent, 'node', None))


def _command(data):
    """({joint: target}, time_s or None) of the data of a send; Refused when it is not such a command."""
    if not isinstance(data, dict):
        raise Refused('bad_data', "send {'joint_names': [...], 'positions': [...]}")
    names, positions = data.get('joint_names'), data.get('positions')
    try:
        values = [float(value) for value in positions]
        time_s = None if data.get('time_s') is None else float(data['time_s'])
        if not names or len(names) != len(values) or len(set(names)) != len(names):
            raise ValueError
    except (TypeError, ValueError):
        raise Refused('bad_data', 'joint_names and positions must be two lists of the same length, each joint once') from None
    if not all(math.isfinite(value) for value in values) or (time_s is not None and not (math.isfinite(time_s) and time_s > 0)):
        raise Refused('bad_data', 'every position (and time_s, above 0) must be a finite number')
    return dict(zip(names, values)), time_s


def _guard_of(check):
    """robot_agent's guard form of `check(data, agent) -> data to send` (Refused = send nothing)."""
    def guard(data, agent):
        from robot_agent.connect.guard import allow, refuse  # noqa: PLC0415
        try:
            return allow(check(data, agent))
        except Refused as err:
            return refuse(err.code, str(err))
    return guard


def vla_arm_guard(config):
    """The guard factory of `vla_bin`'s two command connections."""
    from .skills._vla_io import COMMAND_TOPICS, JOINT_LIMITS, SIDE_JOINTS  # noqa: PLC0415
    from .skills.vla_bin import CONFIG  # noqa: PLC0415
    gate = _Gate()

    def check(data, agent):
        targets, _ = _command(data)
        by_topic = {topic: side for side, topic in COMMAND_TOPICS.items()}
        side = by_topic.get(getattr(agent, 'conn_name', None))  # the topic fixes the arm
        wanted = [side] if side else list(SIDE_JOINTS)
        if not any(list(data['joint_names']) == SIDE_JOINTS[name] for name in wanted):
            raise Refused('bad_joints', 'this connection takes the joints %s in that order'
                          % ' or '.join(', '.join(SIDE_JOINTS[name]) for name in wanted))
        client = _client(agent)
        gate.check(client)
        here = client.state()['joints']
        step = CONFIG['arm_speed_limit'] * GOAL_S  # the farthest one goal may ask for
        sent = []
        for joint, value in targets.items():
            if joint.startswith('gripper'):  # as vla_bin: a gripper has no jump limit
                sent.append(min(max(value, JOINT_LIMITS[joint][0]), JOINT_LIMITS[joint][1]))
                continue
            gap = abs(min(max(value, JOINT_LIMITS[joint][0]), JOINT_LIMITS[joint][1]) - here[joint])  # the jump after the limits
            if gap > CONFIG['max_jump']:
                raise Refused('jump', 'target of %s is %.2f rad from the arm (max %.2f)' % (joint, gap, CONFIG['max_jump']))
            value = min(max(value, here[joint] - step), here[joint] + step)
            sent.append(min(max(value, JOINT_LIMITS[joint][0]), JOINT_LIMITS[joint][1]))
        if data.get('time_s') is not None and float(data['time_s']) < GOAL_S:  # a short time would be a fast move
            return dict(data, positions=sent, time_s=GOAL_S)
        return dict(data, positions=sent)

    return _guard_of(check)


def joint_trajectory_guard(config, profile=None):
    """The guard factory for a user's JointTrajectory connection: the profile's limits, clipped as the service does."""
    from .real.plan import SLACK  # noqa: PLC0415
    from .real.profile import load_real_profile  # noqa: PLC0415
    from .real.safety import SafetyConfig, step_scale  # noqa: PLC0415

    profile = profile or load_real_profile(os.environ.get('AIWORKER_PROFILE') or 'ffw_sg2')
    for fact in ('max_step', 'max_velocity'):
        without = sorted(name for name, joint in profile.joints.items() if getattr(joint, fact) is None)
        if without:  # never an invented number: the check is off for these joints
            LOG.warning('%s guard: profile %s states no %s for %s: that check is off', TRAJECTORY_GUARD, profile.name,
                        fact, ', '.join(without))
    shortest = SafetyConfig().min_duration_s
    gate = _Gate()

    def check(data, agent):
        targets, time_s = _command(data)
        unknown = sorted(name for name in targets if name not in profile.joints)
        if unknown:
            raise Refused('bad_joints', 'profile %s has no joint %s' % (profile.name, ', '.join(unknown)))
        client = _client(agent)
        gate.check(client)
        for name, value in targets.items():
            low, high = profile.limits(name)
            if not low - SLACK <= value <= high + SLACK:
                raise Refused('unreachable', '%s = %.4f is outside [%s, %s]' % (name, value, low, high))
            targets[name] = min(max(value, low), high)
        here = client.joint_state()
        missing = sorted(name for name in targets if name not in here)
        if missing:
            raise Refused('stale', 'no reading of %s' % ', '.join(missing))
        deltas = {name: value - here[name] for name, value in targets.items()}
        steps = {name: profile.joints[name].max_step for name in deltas if profile.joints[name].max_step}
        factor = step_scale({name: deltas[name] for name in steps}, steps)  # one factor: the direction is kept
        sent = {name: here[name] + delta * factor for name, delta in deltas.items()}
        needed = [abs(sent[name] - here[name]) / profile.joints[name].max_velocity
                  for name in sent if profile.joints[name].max_velocity]
        duration = max([time_s or 0.0, shortest, *needed])  # never faster than the profile, never shorter than the service's
        if factor < 1.0:
            print('%s guard: step limited to %.0f%% of the way' % (TRAJECTORY_GUARD, factor * 100), flush=True)
        return {'joint_names': list(sent), 'positions': list(sent.values()), 'time_s': duration}

    return _guard_of(check)


def register():
    """Make the two names selectable; a robot_agent without guards (or none at all) is left alone."""
    try:
        from robot_agent.connect.guard import register_guard  # noqa: PLC0415
    except ImportError:
        return False
    register_guard(VLA_GUARD, vla_arm_guard)
    register_guard(TRAJECTORY_GUARD, joint_trajectory_guard)
    return True
