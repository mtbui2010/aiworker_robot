"""Gripper, lift, head and init skills against the fake motion server."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import math
import unittest

from fake_motion_server import FakeMotionTest

from aiworker_robot.skills.grip import grip
from aiworker_robot.skills.head import moveh
from aiworker_robot.skills.init import init_arm
from aiworker_robot.skills.lift import dlift, lift


class BodyTest(FakeMotionTest):
    def sent(self, index=-1):
        return self.robot.posts('/move_joints')[index]['targets']

    def assert_rejected(self, result, *words):
        """The service refused the target: the code says so and nothing was accepted."""
        self.assert_failed(result, 'outside', *words)
        self.assertEqual((result['status'], result['code']), ('rejected', 'unreachable'), result)
        self.assertEqual(len(self.robot.received), 1)  # asked once, nothing tried after the refusal
        self.robot.received.clear()  # a test may go on with another call

    def assert_refused(self, result, *words):
        """The skill refused by itself: nothing was even asked for."""
        self.assert_failed(result, *words)
        self.assertEqual(self.robot.received, [])

    def assert_failed(self, result, *words):
        self.assertFalse(result['isdone'], result)
        for word in words:
            self.assertIn(word, result['msg'])
        self.assertEqual(self.robot.posts('/move_joints'), [])


class Grip(BodyTest):
    def test_open_and_close_are_the_two_ends_of_the_gripper_joint(self):
        self.assertTrue(grip(None, arm='left', inputs='close')['isdone'])
        self.assertEqual(self.sent(), {'gripper_l_joint1': 1.1})
        out = grip(None, arm='right', inputs='open', speed='0.5')
        self.assertEqual(self.sent(), {'gripper_r_joint1': 0.0})
        self.assertEqual((out['opening_mm'], out['blocked']), (107.6, False))
        self.assertEqual(self.robot.posts('/move_joints')[-1]['speed_scale'], 0.5)

    def test_millimetres_are_linear_between_the_ends(self):
        out = grip(None, inputs='53.8')
        self.assertAlmostEqual(self.sent()['gripper_l_joint1'], 0.55)
        self.assertEqual(out['opening_mm'], 53.8)

    def test_a_width_the_gripper_does_not_have_is_rejected_not_clipped(self):
        self.assert_rejected(grip(None, inputs=500), 'width')
        self.assert_rejected(grip(None, inputs=-5), 'width')

    def test_closing_that_stops_on_an_object_is_done_and_marked_blocked(self):
        self.robot.blocked['gripper_l_joint1'] = 0.7
        out = grip(None, inputs='close')
        self.assertTrue(out['isdone'], out)
        self.assertTrue(out['blocked'])
        self.assertEqual(out['opening_mm'], 39.1)

    def test_closing_that_never_moves_is_a_failure(self):
        self.robot.fail_with = ('aborted', 'motor off')
        out = grip(None, inputs='close')
        self.assertFalse(out['isdone'])
        self.assertIn('motor off', out['msg'])
        self.assertEqual(out['code'], 'blocked')

    def test_a_canceled_close_is_a_failure(self):
        self.robot.blocked['gripper_l_joint1'], self.robot.blocked_status = 0.7, 'canceled'
        self.assertFalse(grip(None, inputs='close')['isdone'])

    def test_opening_that_stops_early_is_a_failure(self):
        self.robot.joints['gripper_l_joint1'] = 1.1
        self.robot.blocked['gripper_l_joint1'] = 0.7
        self.assertFalse(grip(None, inputs='open')['isdone'])

    def test_bad_requests_move_nothing(self):
        self.assert_refused(grip(None), 'inputs')
        self.assert_refused(grip(None, inputs='wide'), 'wide')
        self.assert_refused(grip(None, arm='both', inputs='open'), 'both')
        self.assert_refused(grip(None, inputs='open', force=3), 'force')


class Lift(BodyTest):
    def test_a_height_in_metres_as_text(self):
        out = lift(None, inputs='-0.2')
        self.assertTrue(out['isdone'], out)
        self.assertEqual(self.sent(), {'lift_joint': -0.2})
        self.assertEqual(out['position'], -0.2)

    def test_the_named_heights(self):
        for name, expected in (('lowest', -0.5), ('highest', 0.0), ('home', 0.0)):
            lift(None, inputs=name)
            self.assertEqual(self.sent(), {'lift_joint': expected}, name)

    def test_beyond_the_range_is_rejected_not_clipped(self):
        self.assert_rejected(lift(None, inputs=-0.9), 'lift_joint')
        self.robot.joints['lift_joint'] = -0.45
        self.assert_rejected(dlift(None, inputs=-0.1), 'lift_joint')

    def test_dlift_adds_to_where_the_lift_is(self):
        self.robot.joints['lift_joint'] = -0.2
        self.assertTrue(dlift(None, inputs='-0.1')['isdone'])
        self.assertAlmostEqual(self.sent()['lift_joint'], -0.3)

    def test_bad_requests_move_nothing(self):
        self.assert_refused(lift(None), 'inputs')
        self.assert_refused(lift(None, inputs='top'), 'top')
        self.assert_refused(dlift(None), 'inputs')
        self.assert_refused(dlift(None, inputs='lowest'), 'lowest')

    def test_a_failed_move_is_a_failure(self):
        self.robot.fail_with = ('aborted', 'stuck')
        self.assertFalse(lift(None, inputs=-0.1)['isdone'])


class Head(BodyTest):
    def assert_sent_degrees(self, **expected):
        sent = {name: round(math.degrees(value), 2) for name, value in self.sent().items()}
        self.assertEqual(sent, expected)

    def test_pitch_and_yaw_in_degrees(self):
        out = moveh(None, ry='20', rz=-10)
        self.assertTrue(out['isdone'], out)
        self.assert_sent_degrees(head_joint1=20.0, head_joint2=-10.0)
        self.assertEqual((out['head_ry'], out['head_rz']), (20.0, -10.0))

    def test_only_the_asked_axis_moves(self):
        moveh(None, ry=5)
        self.assert_sent_degrees(head_joint1=5.0)

    def test_names_from_the_profile(self):
        moveh(None, inputs='down, left')
        self.assert_sent_degrees(head_joint1=30.0, head_joint2=18.0)
        moveh(None, rz='right')
        self.assert_sent_degrees(head_joint2=-18.0)

    def test_the_ready_pose_name(self):
        moveh(None, inputs='ready')
        self.assertEqual(self.sent(), {'head_joint1': 0.45, 'head_joint2': 0.0})

    def test_beyond_the_range_is_rejected_not_clipped(self):
        self.assert_rejected(moveh(None, ry=90), 'head_joint1')

    def test_bad_requests_move_nothing(self):
        self.assert_refused(moveh(None), 'nothing to move')
        self.assert_refused(moveh(None, inputs='sideways'), 'sideways')
        self.assert_refused(moveh(None, ry='left'), 'left')


class InitArm(BodyTest):
    def test_arms_then_lift_and_head_then_grippers_open(self):
        out = init_arm(None, speed=0.5)
        self.assertTrue(out['isdone'], out)
        posts = self.robot.posts('/move_joints')
        self.assertEqual(len(posts), 4)
        self.assertEqual(len(posts[0]['targets']), 14)
        self.assertEqual(posts[0]['targets']['arm_r_joint4'], -1.3)
        self.assertEqual(posts[1]['targets'], {'lift_joint': -0.1, 'head_joint1': 0.45, 'head_joint2': 0.0})
        self.assertEqual([p['targets'] for p in posts[2:]],
                         [{'gripper_l_joint1': 0.0}, {'gripper_r_joint1': 0.0}])
        self.assertEqual({p['speed_scale'] for p in posts}, {0.5})

    def test_the_first_failure_stops_the_sequence(self):
        self.robot.fail_with = ('aborted', 'blocked')
        out = init_arm(None)
        self.assertFalse(out['isdone'])
        self.assertIn('arms', out['msg'])
        self.assertEqual(len(self.robot.posts('/move_joints')), 1)

    def test_a_server_that_is_down_is_a_failure_not_a_crash(self):
        self.set_scene_url('http://127.0.0.1:1')
        for result in (init_arm(None), grip(None, inputs='open'), lift(None, inputs=0),
                       dlift(None, inputs=0), moveh(None, ry=0)):
            self.assertFalse(result['isdone'])
            self.assertIn('not reachable', result['msg'])


if __name__ == '__main__':
    unittest.main()
