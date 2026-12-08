"""Forward kinematics of the FFW-SG2 from its URDF: hand-computed geometry, and robot_body's Chain when mujoco is there.

The plain tests need only the standard library. The Chain tests need mujoco and robot_body (python of env sim or
kcare_mujoco, PYTHONPATH=<robot_body checkout>) and skip elsewhere.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import math
import random
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helper next to the tests, also under -m unittest
from body_needed import body_folder  # noqa: E402

from aiworker_robot import urdf_kinematics  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
URDF = ROOT / 'profile' / 'ffw_sg2' / 'ffw_sg2_follower.urdf'
LEFT = ['arm_l_joint%d' % i for i in range(1, 8)]
EE_LEFT = 'end_effector_l_link'  # URDF: arm_l_link7 + (0, 0, -0.215)

try:
    import mujoco  # noqa: F401
    HAVE_ENGINE = True
except ImportError:  # the system python has no mujoco
    HAVE_ENGINE = False


def model():
    return urdf_kinematics.UrdfModel.from_file(URDF)


def near(test, got, want, tol=1e-9):
    test.assertEqual(len(got), len(want))
    for a, b in zip(got, want):
        test.assertAlmostEqual(a, b, delta=tol, msg='%s != %s' % (got, want))


class Parse(unittest.TestCase):
    def test_limits_and_kinds_are_read_from_the_urdf(self):
        urdf = model()
        self.assertEqual(urdf.joint('lift_joint').kind, 'prismatic')
        self.assertEqual((urdf.joint('lift_joint').lower, urdf.joint('lift_joint').upper), (-0.5, 0.0))
        self.assertEqual((urdf.joint('arm_l_joint7').lower, urdf.joint('arm_l_joint7').upper), (-1.5804, 1.8201))
        self.assertEqual((urdf.joint('arm_r_joint7').lower, urdf.joint('arm_r_joint7').upper), (-1.8201, 1.5804))
        self.assertEqual(urdf.joint('arm_l_joint4').axis, (0.0, 1.0, 0.0))

    def test_unknown_names_are_value_errors(self):
        urdf = model()
        with self.assertRaises(ValueError):
            urdf.joint('no_such_joint')
        with self.assertRaises(ValueError):
            urdf.forward('no_such_link', {})
        with self.assertRaises(ValueError):
            urdf.forward(EE_LEFT, {'no_such_joint': 0.0})

    def test_a_value_that_is_not_a_number_is_refused(self):
        with self.assertRaises(ValueError):
            model().forward(EE_LEFT, {'arm_l_joint1': float('nan')})

    def test_the_movable_joints_between_the_root_and_a_link(self):
        self.assertEqual(model().movable_joints(EE_LEFT), ['lift_joint'] + LEFT)


class HandComputedForward(unittest.TestCase):
    """Numbers added up by hand from the origins in the URDF."""

    def test_zero_pose_left_tool_position_and_orientation(self):
        # x: lift -0.0199 (+0.041004 - 0.041004 from joints 4 and 5); y: 0.1045 + 0.123;
        # z: 1.4316 - 0.165 - 0.135 - 0.1489 - 0.1041 - 0.0885 - 0.215
        pos, quat = model().forward(EE_LEFT, {})
        near(self, pos, (-0.0199, 0.2275, 0.5751))
        near(self, quat, (0.0, 0.0, 0.0, 1.0))  # every frame up to the tool is rotation free at zero

    def test_the_right_arm_mirrors_the_left_in_y(self):
        pos, _ = model().forward('end_effector_r_link', {})
        near(self, pos, (-0.0199, -0.2275, 0.5751))

    def test_the_lift_moves_the_tool_straight_down_and_up(self):
        pos, _ = model().forward(EE_LEFT, {'lift_joint': -0.3})
        near(self, pos, (-0.0199, 0.2275, 0.2751))

    def test_joint1_turns_the_hanging_arm_about_y(self):
        # about +y by -90 deg the arm (pointing -z) points forward (+x); the offset from joint1 is (0, 0.123, -0.8565)
        pos, quat = model().forward(EE_LEFT, {'arm_l_joint1': -math.pi / 2})
        near(self, pos, (-0.0199 + 0.8565, 0.2275, 1.4316))
        half = math.sin(-math.pi / 4)
        near(self, quat, (0.0, half, 0.0, math.cos(math.pi / 4)))

    def test_joint4_bends_the_forearm_forward(self):
        # joints 1..3 at zero; joint4 about y by -90 deg: what hangs below joint4 swings to +x
        pos, _ = model().forward(EE_LEFT, {'arm_l_joint4': -math.pi / 2})
        below = 0.1489 + 0.1041 + 0.0885 + 0.215  # joints 5.. and the tool, straight down at zero
        # joint4 sits at x = -0.0199 + 0.041004, z = 1.4316 - 0.165 - 0.135; the tool is (-0.041004, 0, -below) from
        # it, and a turn of -90 deg about y maps that to (below, 0, -0.041004)
        near(self, pos, (-0.0199 + 0.041004 + below, 0.2275, 1.4316 - 0.165 - 0.135 - 0.041004))

    def test_the_tool_offset_is_the_urdf_end_effector_joint(self):
        urdf = model()
        pos7, _ = urdf.forward('arm_l_link7', {})
        pos_ee, _ = urdf.forward(EE_LEFT, {})
        near(self, (pos7[0] - pos_ee[0], pos7[1] - pos_ee[1], pos7[2] - pos_ee[2]), (0.0, 0.0, 0.215))

    def test_the_orientation_is_a_unit_quaternion(self):
        rng = random.Random(1)
        urdf = model()
        for _ in range(20):
            q = {j: rng.uniform(urdf.joint(j).lower, urdf.joint(j).upper) for j in LEFT}
            _, quat = urdf.forward(EE_LEFT, q)
            self.assertAlmostEqual(math.sqrt(sum(c * c for c in quat)), 1.0, places=9)


class MjcfText(unittest.TestCase):
    def test_every_movable_joint_becomes_a_limited_joint_of_the_same_name(self):
        root = ET.fromstring(model().to_mjcf())
        joints = {j.get('name'): j for j in root.iter('joint')}
        self.assertEqual(float(joints['arm_l_joint7'].get('range').split()[0]), -1.5804)
        self.assertEqual(joints['arm_l_joint4'].get('axis'), '0 1 0')
        self.assertEqual(joints['lift_joint'].get('type'), 'slide')
        bodies = {b.get('name') for b in root.iter('body')}
        self.assertIn(EE_LEFT, bodies)
        self.assertIn('arm_r_link7', bodies)


@unittest.skipUnless(HAVE_ENGINE and body_folder() is not None,
                     'needs mujoco and robot_body (python of env sim, PYTHONPATH=<robot_body checkout>)')
class WithRobotBodyChain(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.urdf = model()
        cls.chain = cls.urdf.chain(EE_LEFT, LEFT)

    def test_chain_forward_equals_the_plain_forward(self):
        rng = random.Random(2)
        for _ in range(10):
            q = {j: rng.uniform(self.urdf.joint(j).lower, self.urdf.joint(j).upper) for j in LEFT}
            q['lift_joint'] = rng.uniform(-0.5, 0.0)
            want_pos, want_quat = self.urdf.forward(EE_LEFT, q)
            got_pos, got_quat = self.chain.forward(q)
            near(self, got_pos, want_pos, 1e-6)
            # a quaternion and its negative are the same rotation
            sign = 1.0 if sum(a * b for a, b in zip(got_quat, want_quat)) > 0 else -1.0
            near(self, [sign * c for c in got_quat], want_quat, 1e-6)

    def test_inverse_kinematics_finds_a_pose_it_was_given(self):
        q = {'arm_l_joint1': -0.8, 'arm_l_joint2': 0.3, 'arm_l_joint3': 0.2, 'arm_l_joint4': -1.2,
             'arm_l_joint5': 0.1, 'arm_l_joint6': 0.4, 'arm_l_joint7': 0.2, 'lift_joint': -0.1}
        pos, quat = self.urdf.forward(EE_LEFT, q)
        solved = self.chain.solve(dict(q, arm_l_joint1=-0.6), pos, quat)
        got_pos, _ = self.urdf.forward(EE_LEFT, dict(q, **solved))
        near(self, got_pos, pos, 1e-3)
        for joint, value in solved.items():  # inside the URDF limits
            self.assertTrue(self.urdf.joint(joint).lower <= value <= self.urdf.joint(joint).upper, joint)


if __name__ == '__main__':
    unittest.main()
