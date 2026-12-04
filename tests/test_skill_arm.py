"""Arm skills (degrees and metres) against the fake motion server: what is sent, what comes back, what is refused."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import math
import unittest

from fake_motion_server import FakeMotionTest

from aiworker_robot.skills._rotation import euler_deg_from_quat, quat_from_euler_deg, rotate
from aiworker_robot.skills.arm import arm_joints, arm_pose, movej, movel, movet

LEFT = ['arm_l_joint%d' % i for i in range(1, 8)]
HALF = math.sqrt(0.5)


def degrees_of(targets, names=LEFT):
    """The sent targets back in degrees, in joint order."""
    return [round(math.degrees(targets[name]), 3) for name in names]


class ArmTest(FakeMotionTest):
    def assert_close(self, actual, expected):
        self.assertEqual(len(actual), len(expected))
        for a, b in zip(actual, expected):
            self.assertAlmostEqual(a, b, places=6, msg='%s != %s' % (actual, expected))

    def sent_joints(self):
        return self.robot.posts('/move_joints')[-1]['targets']

    def sent_pose(self):
        return self.robot.posts('/move_cartesian')[-1]

    def set_pose(self, position, rx=0.0, ry=0.0, rz=0.0, arm='left'):
        self.robot.poses[arm] = {'position': list(position), 'quaternion': list(quat_from_euler_deg(rx, ry, rz))}

    def assert_refused(self, result, *words):
        self.assertFalse(result['isdone'], result)
        for word in words:
            self.assertIn(word, result['msg'])
        self.assertEqual(self.robot.received, [])  # nothing was even asked for


class Rotation(unittest.TestCase):
    def test_the_order_is_rz_ry_rx(self):
        turned = rotate(quat_from_euler_deg(90, 0, 90), (0.0, 0.0, 1.0))  # first about x, then about z
        for value, expected in zip(turned, (1.0, 0.0, 0.0)):
            self.assertAlmostEqual(value, expected)

    def test_angles_survive_a_round_trip_also_at_gimbal_lock(self):
        for angles in ((10, 20, 30), (-170, -40, 95), (30, 90, 10), (30, -90, 10)):
            quat = quat_from_euler_deg(*angles)
            again = quat_from_euler_deg(*euler_deg_from_quat(quat))
            self.assertAlmostEqual(abs(sum(a * b for a, b in zip(quat, again))), 1.0, places=6, msg=angles)


class Reading(ArmTest):
    def test_arm_joints_are_seven_angles_in_degrees(self):
        self.robot.joints['arm_r_joint4'] = -math.pi / 2
        out = arm_joints(None, arm='right')
        self.assertTrue(out['isdone'], out)
        self.assertEqual(out['joints'], [0.0, 0.0, 0.0, -90.0, 0.0, 0.0, 0.0])

    def test_arm_pose_is_metres_and_degrees(self):
        self.set_pose([0.31234567, 0.2, 0.9], 10, 20, 30)
        self.assertEqual(arm_pose(None)['pose'], [0.3123, 0.2, 0.9, 10.0, 20.0, 30.0])

    def test_unknown_arm(self):
        self.assert_refused(arm_joints(None, arm='middle'), 'middle')

    def test_a_server_that_is_down_is_a_failure_not_a_crash(self):
        self.set_scene_url('http://127.0.0.1:1')
        for result in (arm_joints(None), arm_pose(None), movej(None, inputs='ready'),
                       movel(None, dz=0.1), movet(None, dz=0.1)):
            self.assertFalse(result['isdone'])
            self.assertIn('not reachable', result['msg'])


class MoveJ(ArmTest):
    def test_the_ready_pose_of_each_arm_comes_from_the_profile(self):
        out = movej(None, arm='left', inputs='ready')
        self.assertTrue(out['isdone'], out)
        self.assertEqual(sorted(self.sent_joints()), LEFT)
        self.assertEqual(self.sent_joints()['arm_l_joint2'], 0.15)
        self.assertEqual(self.sent_joints()['arm_l_joint4'], -1.3)
        self.assertEqual(self.sent_joints()['arm_l_joint3'], 0.0)  # not listed in the pose = home
        movej(None, arm='right', inputs='ready')
        self.assertEqual(self.sent_joints()['arm_r_joint2'], -0.15)

    def test_seven_angles_as_text_with_offsets_added(self):
        out = movej(None, inputs='[0, 10, 0, -90, 0, 0, 0]', dr3='5', speed='0.2')
        self.assertTrue(out['isdone'], out)
        self.assertEqual(degrees_of(self.sent_joints()), [0, 10, 0, -85, 0, 0, 0])
        self.assertEqual(self.robot.posts('/move_joints')[-1]['speed_scale'], 0.2)
        self.assertEqual(out['final_deg']['arm_l_joint4'], -85.0)

    def test_a_relative_move_sends_only_the_joints_it_changes(self):
        self.robot.joints['arm_l_joint4'] = math.radians(-60)
        movej(None, dr3='-10')
        self.assertEqual(list(self.sent_joints()), ['arm_l_joint4'])
        self.assertAlmostEqual(math.degrees(self.sent_joints()['arm_l_joint4']), -70)

    def test_an_absolute_angle_for_one_joint(self):
        movej(None, r0=30)
        self.assertEqual(list(self.sent_joints()), ['arm_l_joint1'])
        self.assertAlmostEqual(math.degrees(self.sent_joints()['arm_l_joint1']), 30)

    def test_an_angle_outside_the_limits_is_refused_not_clipped(self):
        out = movej(None, arm='left', r1=-30)  # the skill asks, the service refuses
        self.assertEqual((out['isdone'], out['status'], out['code']), (False, 'rejected', 'unreachable'), out)
        self.assertIn('arm_l_joint2', out['msg'])
        self.assertIn('outside', out['msg'])
        self.assertEqual(len(self.robot.received), 1)  # asked once, nothing tried after the refusal
        self.assertEqual(self.robot.posts('/move_joints') + self.robot.posts('/move_cartesian'), [])

    def test_rounding_just_past_a_limit_is_clipped_to_it(self):
        movej(None, r1=-0.05)  # left joint2 starts at 0
        self.assertEqual(self.sent_joints()['arm_l_joint2'], 0.0)

    def test_bad_requests_move_nothing(self):
        self.assert_refused(movej(None), 'nothing to move')
        self.assert_refused(movej(None, inputs='fold'), 'fold', 'ready')
        self.assert_refused(movej(None, inputs=[0, 0, 0]), '7')
        self.assert_refused(movej(None, inputs='ready', r0=1), 'inputs')
        self.assert_refused(movej(None, r7=1), 'r7')
        self.assert_refused(movej(None, r0='abc'), 'r0')
        self.assert_refused(movej(None, r0='nan'), 'r0')
        self.assert_refused(movej(None, r0=1, speed=2), 'speed')
        self.assert_refused(movej(None, r0=1, speed=0), 'speed')

    def test_a_move_the_robot_could_not_finish_is_a_failure_with_its_words(self):
        self.robot.fail_with = ('aborted', 'target not reached')
        out = movej(None, inputs='ready')
        self.assertFalse(out['isdone'])
        self.assertIn('target not reached', out['msg'])
        self.assertEqual(out['status'], 'aborted')


class MoveL(ArmTest):
    def test_dz_as_text_moves_straight_up_and_keeps_the_orientation(self):
        self.set_pose([0.4, 0.1, 0.9], 180, 0, 0)
        out = movel(None, dz='0.1')
        self.assertTrue(out['isdone'], out)
        self.assert_close(self.sent_pose()['position'], [0.4, 0.1, 1.0])
        self.assertEqual(self.sent_pose()['quaternion'], list(quat_from_euler_deg(180, 0, 0)))
        self.assertEqual((self.sent_pose()['arm'], self.sent_pose()['speed_scale']), ('left', 1.0))

    def test_absolute_and_relative_add_up_and_missing_axes_stay(self):
        self.set_pose([0.4, 0.1, 0.9], arm='right')
        movel(None, arm='right', x=0.5, dx=0.01, dy=-0.1)
        self.assert_close(self.sent_pose()['position'], [0.51, 0.0, 0.9])

    def test_an_absolute_angle_keeps_the_other_two(self):
        self.set_pose([0.4, 0.1, 0.9], 90, 0, 0)
        movel(None, rz=90)
        self.assert_close(self.sent_pose()['quaternion'], [0.5, 0.5, 0.5, 0.5])

    def test_relative_angles_turn_about_the_base_axes(self):
        self.set_pose([0.4, 0.1, 0.9], 90, 0, 0)
        movel(None, drz=90)
        self.assert_close(self.sent_pose()['quaternion'], list(quat_from_euler_deg(90, 0, 90)))

    def test_bad_requests_move_nothing(self):
        self.assert_refused(movel(None), 'nothing to move')
        self.assert_refused(movel(None, dZ=0.1), 'dZ')
        self.assert_refused(movel(None, dz='up'), 'dz')
        self.assert_refused(movel(None, dz=float('inf')), 'dz')

    def test_unreachable_is_a_failure(self):
        self.robot.fail_with = ('unreachable', 'no joint solution')
        out = movel(None, x=9)
        self.assertEqual((out['isdone'], out['status'], out['code']), (False, 'rejected', 'unreachable'))
        self.assertIn('no joint solution', out['msg'])


class MoveT(ArmTest):
    def test_offsets_are_along_the_tool_axes_without_any_swap(self):
        self.set_pose([0.4, 0.1, 0.9], 180, 0, 0)  # tool pointing down: tool z = -base z, tool y = -base y
        movet(None, dx=0.01, dy=0.02, dz='0.1')
        self.assert_close(self.sent_pose()['position'], [0.41, 0.08, 0.8])
        self.assert_close(self.sent_pose()['quaternion'], [1.0, 0.0, 0.0, 0.0])

    def test_a_yawed_tool_moves_its_x_along_base_y(self):
        self.set_pose([0.4, 0.1, 0.9], 0, 0, 90)
        movet(None, dx=0.1)
        self.assert_close(self.sent_pose()['position'], [0.4, 0.2, 0.9])

    def test_angles_turn_about_the_tool_axes(self):
        self.set_pose([0.4, 0.1, 0.9], 180, 0, 0)
        movet(None, rz=90)
        self.assert_close(self.sent_pose()['quaternion'], [HALF, -HALF, 0.0, 0.0])

    def test_bad_requests_move_nothing(self):
        self.assert_refused(movet(None), 'nothing to move')
        self.assert_refused(movet(None, x=0.1), 'x')


if __name__ == '__main__':
    unittest.main()
