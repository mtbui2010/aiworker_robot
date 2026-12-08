"""The kinematic model of the real service: tool poses and straight lines from the robot's own URDF.

`--kinematics aiworker_robot.real.sg2_kinematics:build` gives the service a robot_body `ArmKinematics` made from the
profile's `tool` field (the URDF and the tool link of each arm). Poses are in the URDF root frame, with the
measured lift included. The tool pose is plain Python; a straight line (movel, movet) needs robot_body's `Chain`, which
needs the mujoco engine: without it a line is refused with that said, never guessed.
"""
from .. import profile as facts
from ..urdf_kinematics import UrdfModel

LINE_STEP_M = 0.005  # distance between two waypoints of a straight line (the sim's value)


class KinematicsError(ValueError):
    """The profile does not name a URDF or a tool link: the service cannot start with this model."""


def build(profile):
    """The ArmKinematics of a RealProfile (the factory `--kinematics` names)."""
    tool = facts.load_body(profile.name).tool  # robot_body's `tool` field of the profile
    urdf_path = facts.PROFILE_DIR.parent / _fact(tool, 'urdf')  # the path is relative to the repo
    tools = _fact(tool, 'tool_link')
    missing = sorted(set(profile.arms) - set(tools))
    if missing:
        raise KinematicsError('profile %s names no tool link for: %s' % (profile.name, ', '.join(missing)))
    return UrdfArmKinematics(UrdfModel.from_file(urdf_path), tools, {arm: list(spec['joints']) for arm, spec in profile.arms.items()})


def _fact(tool, key):
    """The value of a `tool` fact; KinematicsError when the profile has none."""
    fact = tool.get(key)
    if fact is None or fact.value is None:
        raise KinematicsError('the profile does not state tool.%s' % key)
    return fact.value


def _base():
    """robot_body's ArmKinematics, the class the service expects (imported here: robot_body is a dependency)."""
    from robot_body.unified.capabilities.joints import ArmKinematics  # noqa: PLC0415
    return ArmKinematics


class UrdfArmKinematics(_base()):
    """Tool pose by forward kinematics of the URDF; straight lines by robot_body's inverse kinematics on a mujoco model."""

    def __init__(self, urdf, tool_links, arm_joints):
        self.urdf = urdf  # UrdfModel
        self.tool_links = dict(tool_links)  # {arm: link name}
        self.arm_joints = dict(arm_joints)  # {arm: [joint, ...]} the joints a line may move
        self._model = None  # the engine model, made on the first line
        self._chains = {}  # {arm: Chain}

    def tool_pose(self, arm, joints):
        """Pose of the tool of `arm` for these joint values (the other joints count as given)."""
        from robot_body.unified.capabilities.joints import Pose  # noqa: PLC0415
        known = {name: value for name, value in joints.items() if name in self.urdf.movable_joints(self.tool_links[arm])}
        position, quaternion = self.urdf.forward(self.tool_links[arm], known)
        return Pose(tuple(position), tuple(quaternion))

    def linear_path(self, arm, joints, position, quaternion):
        """Joint waypoints of a straight tool line; Unreachable when the engine is missing or a point cannot be reached."""
        from robot_body.unified.capabilities.joints import Unreachable  # noqa: PLC0415
        try:
            from robot_body.kinematics import IKError, linear_path  # noqa: PLC0415
            chain = self._chain(arm)
        except ImportError as err:  # no mujoco or numpy in this python: say so, do not move
            raise Unreachable('a straight line needs the mujoco engine (%s)' % err) from err
        try:
            return linear_path(chain, dict(joints), position, quaternion, step_m=LINE_STEP_M)
        except IKError as err:
            raise Unreachable(str(err)) from err

    def _chain(self, arm):
        """The Chain of one arm over its joints, on the engine model of the URDF (made once)."""
        from robot_body.kinematics import Chain  # noqa: PLC0415
        if arm not in self._chains:
            if self._model is None:
                self._model = self.urdf.mujoco_model()
            self._chains[arm] = Chain(self._model, self.tool_links[arm], self.arm_joints[arm])
        return self._chains[arm]
