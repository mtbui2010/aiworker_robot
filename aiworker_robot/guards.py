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
import os

LOG = logging.getLogger('aiworker_robot.guards')
VLA_GUARD = 'vla_arm'
TRAJECTORY_GUARD = 'joint_trajectory'
GOAL_S = 0.1  # the usual time of one vla_bin goal; a goal is cut to what the speed limit covers in it
MIN_GOAL_S = 0.07  # the shortest goal time let through (vla_bin's point=), the cut stays: up to 1.4 x the speed limit

CUT_VARIABLE = 'AIWORKER_VLA_CUT'  # set where the robot is started, so no command or agent can widen the cut
MAX_CUT = 0.15  # rad


def goal_cut():
    """How far (rad) from the arm one vla_bin goal may ask: CUT_VARIABLE, from the default up to MAX_CUT."""
    from .skills.vla_bin import CONFIG  # noqa: PLC0415
    default = CONFIG['arm_speed_limit'] * GOAL_S
    text = os.environ.get(CUT_VARIABLE, '').strip()
    if not text:
        return default
    try:
        value = float(text)
    except ValueError:
        value = math.nan
    if not math.isfinite(value):
        LOG.warning('%s=%r is not a number: the cut stays %g rad', CUT_VARIABLE, text, default)
        return default
    return min(max(value, default), MAX_CUT)


# robot_body (the gate, the command parsing, the profile-driven guard) and robot_agent (allow / refuse) are imported where
# used: this module is imported at pack import, also where one of them is missing or old.


def _client(agent):
    """The motion client of the agent's node (safe_motion), else one of this process."""
    from .skills._motion_client import motion  # noqa: PLC0415
    return motion(getattr(agent, 'node', None))


def _allow(data):
    from robot_agent.connect.guard import allow  # noqa: PLC0415
    return allow(data)


def _refuse(code, message):
    from robot_agent.connect.guard import refuse  # noqa: PLC0415
    return refuse(code, message)


def vla_arm_guard(config):
    """The guard factory of `vla_bin`'s two command connections."""
    from .skills._vla_io import COMMAND_TOPICS, JOINT_LIMITS, SIDE_JOINTS  # noqa: PLC0415
    from robot_body.skill.trajectory_guard import Gate, Refused, command, guard_of  # noqa: PLC0415
    from .skills.vla_bin import CONFIG  # noqa: PLC0415
    gate = Gate()

    def check(data, agent):
        targets, _ = command(data)
        by_topic = {topic: side for side, topic in COMMAND_TOPICS.items()}
        side = by_topic.get(getattr(agent, 'conn_name', None))  # the topic fixes the arm
        wanted = [side] if side else list(SIDE_JOINTS)
        if not any(list(data['joint_names']) == SIDE_JOINTS[name] for name in wanted):
            raise Refused('bad_joints', 'this connection takes the joints %s in that order'
                          % ' or '.join(', '.join(SIDE_JOINTS[name]) for name in wanted))
        client = _client(agent)
        gate.check(client)
        here = client.state()['joints']
        step = goal_cut()  # the farthest one goal may ask for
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
        if data.get('time_s') is not None and float(data['time_s']) < MIN_GOAL_S:  # a short time would be a fast move
            return dict(data, positions=sent, time_s=MIN_GOAL_S)
        return dict(data, positions=sent)

    return guard_of(check, _allow, _refuse)


def _robot_profile(real):
    """The robot_body RobotProfile of the joints of a RealProfile: what the shared guard reads."""
    from robot_body.profile.schema import Fact, JointSpec, RobotProfile  # noqa: PLC0415

    def fact(value):  # None stays "not stated"; the origin was checked when the profile file was loaded
        return None if value is None else Fact(value, 'assumed', 'copied from the loaded RealProfile')
    joints = tuple(JointSpec(name, joint.kind, 'm' if joint.kind == 'prismatic' else 'rad', fact(joint.lower),
                             fact(joint.upper), fact(None), max_velocity=fact(joint.max_velocity),
                             max_step=fact(joint.max_step)) for name, joint in real.joints.items())
    return RobotProfile(real.name, None, joints)


def joint_trajectory_guard(config, profile=None):
    """The guard factory for a user's JointTrajectory connection: robot_body's, with this robot's profile and service."""
    from robot_body.skill.trajectory_guard import trajectory_guard_factory  # noqa: PLC0415
    from .real.profile import load_real_profile  # noqa: PLC0415
    from .real.safety import SafetyConfig  # noqa: PLC0415

    def load():  # load_real_profile also refuses a profile of another robot than the controllers'
        return _robot_profile(profile or load_real_profile(os.environ.get('AIWORKER_PROFILE') or 'ffw_sg2'))

    factory = trajectory_guard_factory(load, _client, allow=_allow, refuse=_refuse, name=TRAJECTORY_GUARD, log=LOG,
                                       min_duration_s=SafetyConfig().min_duration_s,  # the service's shortest move
                                       read_joints=lambda client: client.joint_state())  # with the finger joints
    return factory(config)


def register():
    """Make the two names selectable; a robot_agent without guards (or none at all) is left alone."""
    try:
        from robot_agent.connect.guard import register_guard  # noqa: PLC0415
    except ImportError:
        return False
    register_guard(VLA_GUARD, vla_arm_guard)
    register_guard(TRAJECTORY_GUARD, joint_trajectory_guard)
    return True
