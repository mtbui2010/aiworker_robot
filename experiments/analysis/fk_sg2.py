"""Forward kinematics of the SG2 arms from the URDF: gripper position (cm) in the frame of arm_base_link.

The lift height is not in the 16-D state and is left out: it moves both hands by the same amount, so a difference between two
hand positions in cm is not affected. Not checked against the real robot (the URDF is not calibrated).
usage: from fk_sg2 import tip_cm;  tip_cm('l', joints)   joints: (..., 7) radians, returns (..., 3) centimetres
"""
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

URDF = Path(__import__('os').path.expandvars('$WORK_ROOT/aiworker_robot/profile/ffw_sg2/ffw_sg2_follower.urdf'))
BASE = 'arm_base_link'


def _rotation(rpy):
    """Rotation matrix of the URDF roll-pitch-yaw (fixed axes x, y, z: R = Rz Ry Rx)."""
    r, p, y = rpy
    cr, sr, cp, sp, cy, sy = np.cos(r), np.sin(r), np.cos(p), np.sin(p), np.cos(y), np.sin(y)
    return np.array([[cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr],
                     [sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr],
                     [-sp, cp * sr, cp * cr]])


def _chain(side):
    """The joints from arm_base_link to end_effector_<side>_link, each (name, type, xyz, rpy, axis)."""
    root = ET.parse(URDF).getroot()
    by_child = {}
    for joint in root.findall('joint'):
        origin = joint.find('origin')
        xyz = [float(v) for v in (origin.get('xyz', '0 0 0') if origin is not None else '0 0 0').split()]
        rpy = [float(v) for v in (origin.get('rpy', '0 0 0') if origin is not None else '0 0 0').split()]
        axis = joint.find('axis')
        axis = [float(v) for v in axis.get('xyz').split()] if axis is not None else [1.0, 0.0, 0.0]
        by_child[joint.find('child').get('link')] = (joint.get('name'), joint.get('type'), joint.find('parent').get('link'), xyz, rpy, axis)
    chain, link = [], 'end_effector_%s_link' % side
    while link != BASE:
        name, kind, parent, xyz, rpy, axis = by_child[link]
        chain.append((name, kind, xyz, rpy, axis))
        link = parent
    return chain[::-1]


_CHAINS = {side: _chain(side) for side in ('l', 'r')}


def _one(side, joints):
    transform = np.eye(4)
    index = 0
    for name, kind, xyz, rpy, axis in _CHAINS[side]:
        local = np.eye(4)
        local[:3, :3] = _rotation(rpy)
        local[:3, 3] = xyz
        if kind in ('revolute', 'continuous'):
            a = np.array(axis) / np.linalg.norm(axis)
            theta = joints[index]
            index += 1
            k = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
            rot = np.eye(3) + np.sin(theta) * k + (1 - np.cos(theta)) * (k @ k)
            motion = np.eye(4)
            motion[:3, :3] = rot
            local = local @ motion
        transform = transform @ local
    return transform[:3, 3] * 100.0


def tip_cm(side, joints):
    """Gripper position in cm, for one pose (7,) or many (..., 7)."""
    joints = np.asarray(joints, dtype=float)
    flat = joints.reshape(-1, 7)
    out = np.array([_one(side, row) for row in flat])
    return out.reshape(joints.shape[:-1] + (3,))


if __name__ == '__main__':
    assert sum(1 for c in _CHAINS['l'] if c[1] in ('revolute', 'continuous')) == 7, 'left chain must have 7 moving joints'
    print('left tip at zero pose (cm):', np.round(tip_cm('l', np.zeros(7)), 1), ' right:', np.round(tip_cm('r', np.zeros(7)), 1))
