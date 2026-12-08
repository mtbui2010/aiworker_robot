"""RealProfile: what the real service needs of a robot profile, read from the profile files and controllers.yaml.

Joint limits and speeds come from `profile/<name>.yaml` through robot_body's profile loader (never from code); the
gripper mapping from its `hardware_facts` (the same facts the skills use); the controllers from controllers.yaml.
A missing limit, joint or fact stops the start: nothing is guessed.
"""
from dataclasses import dataclass, field
from pathlib import Path

import yaml

CONTROLLERS_FILE = Path(__file__).resolve().parent / 'controllers.yaml'
ROBOT = 'ffw_sg2'  # the key of controllers.yaml; the real robot of the contract


class RealProfileError(ValueError):
    """The profile, the controllers file or a fact cannot be used."""


@dataclass(frozen=True)
class JointLimits:
    """One joint: kind (revolute or prismatic), limits (rad or m) and the profile's speed fact if it has one."""

    name: str
    kind: str
    lower: float
    upper: float
    max_velocity: float = None
    max_step: float = None  # the profile's per-command step cap (m or rad), None when it has none


@dataclass(frozen=True)
class GripperMap:
    """The linear map between the opening (m) and the finger joint (rad); the facts are the skills' own."""

    joint: str
    closed_mm: float
    open_mm: float
    at_open_rad: float
    at_closed_rad: float

    @property
    def max_width(self):
        return self.open_mm / 1000.0

    def angle_of(self, width_m):
        """The finger joint value of an opening in m (the formula of the skills' finger_angle)."""
        share = (width_m * 1000.0 - self.closed_mm) / (self.open_mm - self.closed_mm)
        return self.at_closed_rad + (self.at_open_rad - self.at_closed_rad) * share

    def width_of(self, angle):
        """The opening in m of a finger joint value."""
        share = (angle - self.at_closed_rad) / (self.at_open_rad - self.at_closed_rad)
        return (self.closed_mm + (self.open_mm - self.closed_mm) * share) / 1000.0


@dataclass(frozen=True)
class RealProfile:
    name: str
    joints: dict  # {joint: JointLimits}
    controllers: dict  # {controller: [joint, ...]}
    arms: dict  # {'left': {'joints': [...], 'gripper': finger joint}}
    grippers: dict  # {'left': GripperMap}
    poses: dict = field(default_factory=dict)  # {'ready': {joint: value}}: the profile's named poses (the sim starts in `ready`)
    base_limits: dict = field(default_factory=dict)  # {max_linear_m_s, ...}: the base facts the profile states (none: the defaults)
    lidars: dict = field(default_factory=dict)  # {'left': {frame, x, y, z, yaw_rad}} where the lidars sit in base_link
    gripper_assumed: bool = False  # True when any finger fact (opening, open angle, closed angle) is not `sourced`
    allow_assumed_limits: bool = False  # the profile's own switch: an assumed number may drive the robot's hardware

    def joint_names(self):
        return list(self.joints)

    def limits(self, name):
        """(lower, upper) of a joint, or None when the profile has none."""
        joint = self.joints.get(name)
        return None if joint is None else (joint.lower, joint.upper)

    def controller_of(self, name):
        for controller, names in self.controllers.items():
            if name in names:
                return controller
        return None

    def finger_arms(self):
        """{finger joint: arm name}."""
        return {spec['gripper']: arm for arm, spec in self.arms.items()}


def load_real_profile(name, profile_dir=None, robot=ROBOT):
    """The RealProfile of profile/<name>.yaml; RealProfileError for anything missing or inconsistent."""
    from .. import profile as facts  # noqa: PLC0415  (its load_body is the one call of robot_body's load_profile)

    try:
        body = facts.load_body(name, profile_dir)  # the file is read ONCE: limits, joints and facts all come from this
        tree = facts.checked_tree(body)
    except facts.ProfileError as err:
        raise RealProfileError('profile %s is not usable: %s' % (name, err)) from err
    if body.name != robot:  # controllers.yaml belongs to one robot: another robot's profile must not drive its controllers
        raise RealProfileError('profile %s is the profile of %r, but controllers.yaml holds the controllers of %r: '
                               'a robot is never run on the controllers of another' % (name, body.name, robot))
    joints = {spec.name: _limits(spec) for spec in body.joints}
    declared = _declared(robot)
    controllers = {controller: list(names) for controller, names in declared['controllers'].items()}
    missing = sorted({joint for names in controllers.values() for joint in names} - set(joints))
    if missing:  # a controller joint with no limits would be commanded unchecked
        raise RealProfileError('profile %s has no limits for %s' % (name, ', '.join(missing)))
    arms = {arm: {'joints': list(spec['joints']), 'gripper': spec['gripper']} for arm, spec in declared['arms'].items()}
    # a robot whose open/close angles are not stated has no gripper map: its grippers are not driven, nothing is guessed
    grippers = {arm: _gripper(tree, spec['gripper']) for arm, spec in arms.items()} if _gripper_known(tree) else {}
    poses = {pose: {joint: float(value) for joint, value in values.items()} for pose, values in body.poses.items()}
    base_limits = {key: facts.value(tree, 'base.limits.' + key) for key in BASE_LIMIT_FACTS
                   if facts.value(tree, 'base.limits.' + key) is not None}  # only what the profile states
    lidars = {side: dict(facts.value(tree, 'base.lidars.' + side)) for side in ('left', 'right')
              if facts.value(tree, 'base.lidars.' + side) is not None}
    return RealProfile(str(name), joints, controllers, arms, grippers, poses, base_limits, lidars,
                       gripper_assumed=_gripper_assumed(tree), allow_assumed_limits=body.allow_assumed_limits is True)


def _limits(spec):
    """JointLimits of a robot_body JointSpec."""
    speed = None if spec.max_velocity is None else spec.max_velocity.value
    step = None if spec.max_step is None else spec.max_step.value
    return JointLimits(spec.name, spec.kind, float(spec.lower.value), float(spec.upper.value), speed, step)


def _declared(robot):
    """The controllers.yaml block of a robot."""
    data = yaml.safe_load(CONTROLLERS_FILE.read_text(encoding='utf-8'))
    if robot not in data:
        raise RealProfileError('controllers.yaml has no robot %r (has: %s)' % (robot, ', '.join(sorted(data))))
    return data[robot]


BASE_LIMIT_FACTS = ('max_linear_m_s', 'max_angular_rad_s', 'watchdog_s', 'stop_distance_m')  # base.limits.* of the profile
GRIPPER_FACTS = ('grippers.opening_mm', 'grippers.joint_at_open_rad', 'grippers.joint_at_closed_rad')


def _gripper_known(tree):
    """True when the profile states the opening and both finger angles (a null one means not known)."""
    from .. import profile as facts  # noqa: PLC0415

    return all(facts.value(tree, path) is not None for path in GRIPPER_FACTS)


def _gripper_assumed(tree):
    """True when a finger fact the map rests on is anything but `sourced` (an unknown source counts as assumed)."""
    from .. import profile as facts  # noqa: PLC0415

    return any((facts.get_fact(tree, path) or {}).get('source') != 'sourced' for path in GRIPPER_FACTS)


def _gripper(tree, finger):
    """The GripperMap of the profile's gripper facts; an inconsistent fact stops the start."""
    from .. import profile as facts  # noqa: PLC0415

    (closed_mm, open_mm), at_open, at_closed = [facts.value(tree, path) for path in GRIPPER_FACTS]
    if open_mm == closed_mm or at_open == at_closed:
        raise RealProfileError('the gripper facts give no range')
    return GripperMap(finger, float(closed_mm), float(open_mm), float(at_open), float(at_closed))
