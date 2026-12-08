"""Forward kinematics and a kinematics-only MuJoCo model from a robot's URDF (joint tree, limits, origins).

Standard library only, so it runs wherever the repo's tests run. Meshes and masses are NOT read: the point is
tool poses for robot_body's `Chain` (inverse kinematics, straight lines) on a robot that has no sim model.
Poses are in the URDF root link frame, positions in m, quaternions (x, y, z, w) like robot_body.
"""
import math
import xml.etree.ElementTree as ET
from dataclasses import dataclass

TINY_MASS = '0.001'  # kg; the engine wants some mass on a body that moves, the value never matters here
TINY_INERTIA = '1e-6 1e-6 1e-6'


@dataclass(frozen=True)
class UrdfJoint:
    """One URDF joint with the facts kinematics needs."""

    name: str
    kind: str  # revolute, continuous, prismatic or fixed
    parent: str  # parent link name
    child: str  # child link name
    xyz: tuple  # origin position in the parent frame, m
    rpy: tuple  # origin orientation in the parent frame, rad (roll, pitch, yaw)
    axis: tuple  # motion axis in the joint frame
    lower: float  # None without a limit
    upper: float
    velocity: float
    mimic: tuple  # (joint name, multiplier, offset) or None


def _numbers(text, count, default):
    """A tuple of `count` floats from 'a b c', or the default when the attribute is missing."""
    values = tuple(float(x) for x in text.split()) if text else default
    if len(values) != count:
        raise ValueError('expected %d numbers, got %r' % (count, text))
    return values


def _joint_from(node):
    """An UrdfJoint from a <joint> element."""
    origin, axis = node.find('origin'), node.find('axis')
    limit, mimic = node.find('limit'), node.find('mimic')
    get = (lambda element, key: element.get(key) if element is not None else None)  # None-safe attribute
    bounds = [get(limit, key) for key in ('lower', 'upper', 'velocity')]
    return UrdfJoint(
        name=node.get('name'), kind=node.get('type'),
        parent=node.find('parent').get('link'), child=node.find('child').get('link'),
        xyz=_numbers(get(origin, 'xyz'), 3, (0.0, 0.0, 0.0)), rpy=_numbers(get(origin, 'rpy'), 3, (0.0, 0.0, 0.0)),
        axis=_numbers(get(axis, 'xyz'), 3, (1.0, 0.0, 0.0)),
        lower=None if bounds[0] is None else float(bounds[0]), upper=None if bounds[1] is None else float(bounds[1]),
        velocity=None if bounds[2] is None else float(bounds[2]),
        mimic=None if mimic is None else (mimic.get('joint'), float(mimic.get('multiplier', 1)),
                                          float(mimic.get('offset', 0))))


# ----- 4x4 transforms as (rotation 3x3 rows, position) -----
def _identity():
    return ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)), (0.0, 0.0, 0.0)


def _compose(a, b):
    """The transform a followed by b (b expressed in a's frame)."""
    (ra, pa), (rb, pb) = a, b
    rot = tuple(tuple(sum(ra[i][k] * rb[k][j] for k in range(3)) for j in range(3)) for i in range(3))
    pos = tuple(pa[i] + sum(ra[i][k] * pb[k] for k in range(3)) for i in range(3))
    return rot, pos


def _rpy_matrix(roll, pitch, yaw):
    """URDF rotation: about fixed x (roll), then y (pitch), then z (yaw), i.e. Rz * Ry * Rx."""
    cr, sr, cp, sp, cy, sy = math.cos(roll), math.sin(roll), math.cos(pitch), math.sin(pitch), math.cos(yaw), math.sin(yaw)
    return ((cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr),
            (sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr),
            (-sp, cp * sr, cp * cr))


def _axis_matrix(axis, angle):
    """Rotation by `angle` about the axis (Rodrigues' formula)."""
    norm = math.sqrt(sum(c * c for c in axis))
    x, y, z = (c / norm for c in axis)
    c, s = math.cos(angle), math.sin(angle)
    t = 1.0 - c
    return ((t * x * x + c, t * x * y - s * z, t * x * z + s * y),
            (t * x * y + s * z, t * y * y + c, t * y * z - s * x),
            (t * x * z - s * y, t * y * z + s * x, t * z * z + c))


def _quaternion(rot):
    """(x, y, z, w) of a rotation matrix, w >= 0."""
    trace = rot[0][0] + rot[1][1] + rot[2][2]
    if trace > 0.0:  # the common branch: w is the largest part
        s = math.sqrt(trace + 1.0) * 2.0
        w, x, y, z = s / 4.0, (rot[2][1] - rot[1][2]) / s, (rot[0][2] - rot[2][0]) / s, (rot[1][0] - rot[0][1]) / s
    else:  # pick the largest diagonal entry, for numerical safety
        i = max(range(3), key=lambda k: rot[k][k])
        j, k = (i + 1) % 3, (i + 2) % 3
        s = math.sqrt(rot[i][i] - rot[j][j] - rot[k][k] + 1.0) * 2.0
        parts = [0.0, 0.0, 0.0]
        parts[i] = s / 4.0
        parts[j] = (rot[j][i] + rot[i][j]) / s
        parts[k] = (rot[k][i] + rot[i][k]) / s
        w = (rot[k][j] - rot[j][k]) / s
        x, y, z = parts
    if w < 0.0:  # q and -q are one rotation: report the one with w >= 0
        w, x, y, z = -w, -x, -y, -z
    return x, y, z, w


def _quaternion_wxyz_text(rpy):
    """MJCF `quat` text (w x y z) of an URDF origin rotation."""
    x, y, z, w = _quaternion(_rpy_matrix(*rpy))
    return '%.12g %.12g %.12g %.12g' % (w, x, y, z)


def _text(values):
    return ' '.join('%.12g' % v for v in values)


class UrdfModel:
    """The joint tree of a URDF: forward kinematics and a kinematics-only MJCF."""

    def __init__(self, joints):
        joints = list(joints)  # walked more than once below
        self._joints = {joint.name: joint for joint in joints}
        self._by_child = {joint.child: joint for joint in joints}  # each link has one parent joint
        parents = {joint.parent for joint in joints}
        roots = parents - set(self._by_child)  # the link nothing is a child of
        if len(roots) != 1:
            raise ValueError('a URDF needs exactly one root link, found %s' % sorted(roots))
        self.root = roots.pop()

    @classmethod
    def from_file(cls, path):
        """Read the joints of a URDF file."""
        return cls(_joint_from(node) for node in ET.parse(str(path)).getroot().findall('joint'))

    def joint(self, name):
        """The UrdfJoint called `name`; ValueError when there is none."""
        if name not in self._joints:
            raise ValueError('unknown joint %r' % (name,))
        return self._joints[name]

    def links(self):
        """Every link name."""
        return {self.root} | set(self._by_child)

    def _path(self, link):
        """The joints from the root down to `link`."""
        if link not in self.links():
            raise ValueError('unknown link %r' % (link,))
        path = []
        while link != self.root:
            joint = self._by_child[link]
            path.append(joint)
            link = joint.parent
        return path[::-1]

    def movable_joints(self, link):
        """Names of the joints between the root and `link` that move (not the fixed ones)."""
        return [joint.name for joint in self._path(link) if joint.kind != 'fixed']

    def forward(self, link, q=None):
        """(position, quaternion) of `link` in the root frame; q = {joint: value}, missing joints are 0."""
        q = dict(q or {})
        for name, value in q.items():
            self.joint(name)  # a typo must not become a pose
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError('joint %r needs a finite number, got %r' % (name, value))
        pose = _identity()
        for joint in self._path(link):
            pose = _compose(pose, (_rpy_matrix(*joint.rpy), joint.xyz))  # the joint origin
            pose = _compose(pose, self._motion(joint, q))  # then what the joint does
        return pose[1], _quaternion(pose[0])

    def _motion(self, joint, q):
        """The transform made by the joint's own value."""
        if joint.kind == 'fixed':
            return _identity()
        value = q.get(joint.name)
        if value is None and joint.mimic is not None:  # a follower finger: its leader's value
            leader, multiplier, offset = joint.mimic
            value = multiplier * q.get(leader, 0.0) + offset
        value = value or 0.0
        if joint.kind == 'prismatic':
            norm = math.sqrt(sum(c * c for c in joint.axis))
            return _identity()[0], tuple(value * c / norm for c in joint.axis)
        return _axis_matrix(joint.axis, value), (0.0, 0.0, 0.0)

    # ----- MuJoCo -----
    def to_mjcf(self):
        """MJCF text of the joint tree: one body per link, one joint per moving URDF joint, no geometry.

        Bodies and joints keep the URDF names. Mimic joints become ordinary joints (kinematics only)."""
        root = ET.Element('mujoco', model='urdf_kinematics')
        ET.SubElement(root, 'compiler', angle='radian')
        world = ET.SubElement(root, 'worldbody')
        self._add_body(world, self.root, None)
        return ET.tostring(root, encoding='unicode')

    def _add_body(self, parent, link, joint):
        """The body of `link` below `parent`, then the bodies of its children."""
        body = ET.SubElement(parent, 'body', name=link)
        if joint is not None:  # the body sits at the joint origin
            body.set('pos', _text(joint.xyz))
            body.set('quat', _quaternion_wxyz_text(joint.rpy))
            ET.SubElement(body, 'inertial', pos='0 0 0', mass=TINY_MASS, diaginertia=TINY_INERTIA)
            self._add_joint(body, joint)
        for child in sorted((j for j in self._joints.values() if j.parent == link), key=lambda j: j.name):
            self._add_body(body, child.child, child)

    @staticmethod
    def _add_joint(body, joint):
        """The engine joint of a moving URDF joint."""
        if joint.kind == 'fixed':
            return
        element = ET.SubElement(body, 'joint', name=joint.name, axis=_text(joint.axis),
                                type='slide' if joint.kind == 'prismatic' else 'hinge')
        if joint.kind != 'continuous' and joint.lower is not None and joint.upper is not None:
            element.set('range', _text((joint.lower, joint.upper)))  # limits as in the URDF

    def mujoco_model(self):
        """The engine model (mujoco is imported here, on first use)."""
        import mujoco  # noqa: PLC0415  (lazy: this module imports without the engine)
        return mujoco.MjModel.from_xml_string(self.to_mjcf())

    def chain(self, link, joints, tool_pos=(0, 0, 0), tool_quat=(0, 0, 0, 1)):
        """A robot_body Chain moving a tool fixed on `link` (tool pose in the link frame)."""
        from robot_body.kinematics import Chain  # noqa: PLC0415  (lazy: robot_body needs the engine)
        return Chain(self.mujoco_model(), link, joints, tool_pos, tool_quat)
