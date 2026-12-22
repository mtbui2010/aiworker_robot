"""movet on the SG2: +dz goes OUT along the fingers (the URDF tool z points back to the wrist), other robots keep the URDF frame."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helpers next to the tests
from aiworker_robot.skills import arm  # noqa: E402

START = {'position': [0.4, 0.2, 0.9], 'quaternion': [0.0, 0.0, 0.0, 1.0]}  # the tool frame equals the base frame (xyzw)


class FakeClient:
    """Answers the tool pose only; nothing moves."""

    def tool_pose(self, arm_name):
        return START


def target_of(profile, **axes):
    """(position, quaternion) movet sends for the given axes on the given profile, with the motion stubbed."""
    sent = {}

    def capture(client, what, arm_side, position, quaternion, scale, start):
        sent['target'] = (position, quaternion)
        return {'status': 'succeeded'}

    with mock.patch.dict(os.environ, {'AIWORKER_PROFILE': profile}), \
            mock.patch.object(arm, 'motion', lambda node=None: FakeClient()), mock.patch.object(arm, '_move_tool', capture):
        arm.movet(arm='right', **axes)
    return sent['target']


class MovetToolZ(unittest.TestCase):
    def test_sg2_positive_dz_goes_against_the_urdf_z(self):
        position, _ = target_of('ffw_sg2', dz=0.05)
        self.assertAlmostEqual(position[2], 0.9 - 0.05)  # the URDF z is up here, so out along the fingers is -z

    def test_sg2_negative_dz_is_the_opposite(self):
        position, _ = target_of('ffw_sg2', dz=-0.05)
        self.assertAlmostEqual(position[2], 0.9 + 0.05)

    def test_sg2_dx_and_dy_keep_their_urdf_direction(self):
        position, _ = target_of('ffw_sg2', dx=0.03, dy=-0.02)
        self.assertAlmostEqual(position[0], 0.4 + 0.03)
        self.assertAlmostEqual(position[1], 0.2 - 0.02)

    def test_sg2_turn_about_z_is_mirrored(self):
        _, quaternion = target_of('ffw_sg2', rz=30.0)
        _, plain = target_of('ffw_bg2', rz=-30.0)  # a robot not listed keeps the URDF frame: -30 there is +30 here
        for got, want in zip(quaternion, plain):
            self.assertAlmostEqual(got, want)

    def test_a_robot_not_listed_keeps_the_urdf_frame(self):
        position, _ = target_of('ffw_bg2', dz=0.05)
        self.assertAlmostEqual(position[2], 0.9 + 0.05)


if __name__ == '__main__':
    unittest.main()
