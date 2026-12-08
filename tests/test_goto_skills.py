"""The skills split a long move into several clipped steps through the real service (FakeLink, SG2 profile).

movej, moveh, lift, dlift, grip, init_arm and the straight lines (movel, movet) go to a far target; the service's clip and
limits stay as they are (every command it gets is still at most one step), and a refusal or a stop ends the sequence.
Nothing here can reach a robot (tests/real_buttons.py).
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helpers next to the tests, also under -m unittest
from real_buttons import BENT, RealButtonsTest  # noqa: E402

try:
    import robot_agent  # noqa: F401
    HAVE_ROBOT_AGENT = True
except ImportError:  # the system python has no robot_agent: these tests skip
    HAVE_ROBOT_AGENT = False
try:
    import mujoco  # noqa: F401
    HAVE_ENGINE = True
except ImportError:  # a straight line needs the engine (env sim)
    HAVE_ENGINE = False


def biggest_step(link, joint):
    """The largest change of one joint between two commands the link got, from where it started (0.0)."""
    before, biggest = 0.0, 0.0
    for goal in link.sent:
        if joint in goal.joints:
            value = goal.points[-1].positions[joint]
            biggest, before = max(biggest, abs(value - before)), value
    return biggest


@unittest.skipUnless(HAVE_ROBOT_AGENT, 'needs robot_agent (python of env sym)')
class JointGoTo(RealButtonsTest):
    def test_movej_to_a_far_joint_angle_arrives_in_clipped_steps(self):
        from aiworker_robot.skills.arm import movej  # noqa: PLC0415
        self.arm()
        out = movej(None, arm='left', r0=-40)  # 0.7 rad: the service clips at 0.1
        self.assertTrue(out['isdone'], out)
        self.assertAlmostEqual(self.link.positions['arm_l_joint1'], -0.698, delta=0.02)
        self.assertGreaterEqual(len(self.link.sent), 7)
        self.assertLessEqual(biggest_step(self.link, 'arm_l_joint1'), 0.1 + 1e-9)  # the clip was never bypassed

    def test_a_named_pose_far_from_here_is_reached_by_both_arms_together(self):
        from aiworker_robot.skills.arm import movej  # noqa: PLC0415
        self.arm()
        self.assertTrue(movej(None, arm='left', inputs='pick_ready')['isdone'])
        self.assertTrue(movej(None, arm='right', inputs='pick_ready')['isdone'])
        for joint, value in self.profile.poses['pick_ready'].items():
            if joint.startswith('arm_'):
                self.assertAlmostEqual(self.link.positions[joint], value, delta=0.02, msg=joint)

    def test_a_target_past_a_limit_is_still_refused_and_nothing_moves(self):
        from aiworker_robot.skills.arm import movej  # noqa: PLC0415
        self.arm()
        out = movej(None, arm='left', r3=-300)
        self.assertFalse(out['isdone'], out)
        self.assertIn('outside', out['msg'])
        self.assertEqual(self.link.sent, [])

    def test_the_head_goes_to_a_named_angle_in_steps(self):
        from aiworker_robot.skills.head import moveh  # noqa: PLC0415
        self.arm()
        out = moveh(None, inputs='down')  # 30 degrees = 0.52 rad
        self.assertTrue(out['isdone'], out)
        self.assertAlmostEqual(self.link.positions['head_joint1'], 0.5236, delta=0.02)
        self.assertGreaterEqual(len(self.link.sent), 5)

    def test_lift_goes_to_the_lowest_height_in_clipped_steps(self):
        from aiworker_robot.skills.lift import lift  # noqa: PLC0415
        self.arm()
        out = lift(None, inputs='lowest')  # 0.5 m at 0.02 m a step
        self.assertTrue(out['isdone'], out)
        self.assertAlmostEqual(self.link.positions['lift_joint'], -0.5, delta=0.005)
        self.assertLessEqual(biggest_step(self.link, 'lift_joint'), 0.02 + 1e-9)

    def test_dlift_adds_to_the_measured_height_in_steps(self):
        from aiworker_robot.skills.lift import dlift  # noqa: PLC0415
        self.arm()
        out = dlift(None, inputs=-0.1)
        self.assertTrue(out['isdone'], out)
        self.assertAlmostEqual(self.link.positions['lift_joint'], -0.1, delta=0.005)

    def test_init_arm_from_a_far_pose_reaches_ready_with_the_grippers_open(self):
        from aiworker_robot.skills.init import init_arm  # noqa: PLC0415
        self.link.positions.update({'arm_l_joint1': 0.5, 'arm_r_joint4': -1.2, 'lift_joint': -0.3, 'head_joint1': 0.3})
        self.arm()
        out = init_arm(None)
        self.assertTrue(out['isdone'], out)
        ready = self.profile.poses['ready']
        for joint in ('arm_l_joint1', 'arm_r_joint4', 'lift_joint', 'head_joint1'):
            self.assertAlmostEqual(self.link.positions[joint], ready.get(joint, 0.0), delta=0.02, msg=joint)

    def test_grip_close_goes_all_the_way_in_clipped_finger_steps(self):
        from aiworker_robot.skills.grip import grip  # noqa: PLC0415
        self.arm()
        out = grip(None, arm='left', inputs='close')
        self.assertTrue(out['isdone'], out)
        self.assertAlmostEqual(self.link.positions['gripper_l_joint1'], 1.1, delta=0.02)
        self.assertAlmostEqual(out['opening_mm'], 0.0, delta=2.0)
        self.assertGreaterEqual(len(self.link.sent), 10)  # 1.1 rad at 0.1 rad a step

    def test_grip_close_on_an_object_is_done_blocked_even_when_a_step_starts_on_it(self):
        from aiworker_robot.skills.grip import grip  # noqa: PLC0415
        self.link.blocked['gripper_l_joint1'] = 0.5  # an object stops the finger at 0.5 rad
        self.arm()
        out = grip(None, arm='left', inputs='close')
        self.assertTrue(out['isdone'], out)
        self.assertTrue(out['blocked'], out)
        self.assertAlmostEqual(self.link.positions['gripper_l_joint1'], 0.5, delta=0.02)


@unittest.skipUnless(HAVE_ROBOT_AGENT, 'needs robot_agent (python of env sym)')
class Interruptions(RealButtonsTest):
    def disarm_after(self, count):
        """Make the link disarm the service as it gets its `count`-th goal (the Disarm button, pressed meanwhile)."""
        real_send = self.link.send_trajectory
        seen = []

        def send(controller, joints, points):
            seen.append(controller)
            goal = real_send(controller, joints, points)
            if len(seen) == count:
                self.api.disarm()
            return goal

        self.link.send_trajectory = send

    def test_disarm_in_the_middle_ends_the_sequence_with_the_services_reason(self):
        from aiworker_robot.skills.arm import movej  # noqa: PLC0415
        self.arm()
        self.disarm_after(3)
        out = movej(None, arm='left', r0=-40)
        self.assertFalse(out['isdone'], out)
        self.assertIn('disarmed', out['msg'])
        self.assertEqual(len(self.link.sent), 3)  # nothing was sent after the disarm
        self.assertGreater(self.link.positions['arm_l_joint1'], -0.4)  # the move did not go on

    def test_the_agents_stop_ends_the_sequence_at_once(self):
        from aiworker_robot.skills import _motion_client  # noqa: PLC0415
        from aiworker_robot.skills.arm import movej  # noqa: PLC0415
        self.arm()
        calls = []

        def reason():
            calls.append(1)
            return 'cancel' if len(calls) > 3 else ''

        with mock.patch.object(_motion_client.FLAGS, 'reason', reason):
            out = movej(None, arm='left', r0=-40)
        self.assertFalse(out['isdone'], out)
        self.assertIn('cancel', out['msg'])
        self.assertEqual(len(self.link.sent), 3)

    def test_the_stop_button_between_two_steps_ends_the_sequence_and_is_counted_in_the_safety_status(self):
        from aiworker_robot.skills.arm import movej  # noqa: PLC0415
        self.arm()
        self.assertEqual(self.api.safety()['stops'], 0)
        real_send = self.link.send_trajectory
        seen = []

        def send(controller, joints, points):
            seen.append(controller)
            goal = real_send(controller, joints, points)  # an instant goal: it has ended when the stop comes
            if len(seen) == 3:
                self.api.stop()  # the STOP button, just after a step
            return goal

        self.link.send_trajectory = send
        out = movej(None, arm='left', r0=-40)
        self.assertFalse(out['isdone'], out)
        self.assertEqual(len(self.link.sent), 3)  # no step after the stop
        self.assertEqual(self.api.safety()['stops'], 1)

    def test_an_emergency_stop_in_the_middle_ends_the_sequence(self):
        from aiworker_robot.skills.lift import lift  # noqa: PLC0415
        self.arm()
        real_send = self.link.send_trajectory
        seen = []

        def send(controller, joints, points):
            seen.append(controller)
            goal = real_send(controller, joints, points)
            if len(seen) == 2:
                self.api.estop()
            return goal

        self.link.send_trajectory = send
        out = lift(None, inputs='lowest')
        self.assertFalse(out['isdone'], out)
        self.assertEqual(len(self.link.sent), 2)

    def test_a_move_cut_by_the_time_budget_is_in_progress_with_its_share(self):
        from aiworker_robot.skills import _stepper  # noqa: PLC0415
        from aiworker_robot.skills.lift import lift  # noqa: PLC0415
        self.arm()
        with mock.patch.object(_stepper, 'BUDGET_S', 0.0):
            out = lift(None, inputs='lowest')
        self.assertFalse(out['isdone'], out)
        self.assertEqual((out['status'], out['partial']), ('in_progress', True))
        self.assertAlmostEqual(out['fraction'], 0.04, delta=0.01)  # one 0.02 m step of 0.5 m
        self.assertIn('in progress', out['msg'])
        self.assertEqual(len(self.link.sent), 1)

    def test_a_blocked_joint_ends_the_move_with_the_blocked_failure(self):
        from aiworker_robot.skills.arm import movej  # noqa: PLC0415
        self.link.blocked['arm_l_joint1'] = -0.25
        self.arm()
        out = movej(None, arm='left', r0=-40)
        self.assertFalse(out['isdone'], out)
        self.assertEqual(out['code'], 'blocked')


@unittest.skipUnless(HAVE_ROBOT_AGENT and HAVE_ENGINE, 'needs robot_agent and the mujoco engine (python of env sim)')
class LineGoTo(RealButtonsTest):
    start_from = BENT

    def test_a_long_straight_line_is_made_in_several_requests(self):
        from aiworker_robot.skills.arm import arm_pose, movel  # noqa: PLC0415
        self.arm()
        before = arm_pose(None, arm='left')['pose']
        out = movel(None, arm='left', dz=0.12)
        self.assertTrue(out['isdone'], out)
        after = arm_pose(None, arm='left')['pose']
        self.assertAlmostEqual(after[2] - before[2], 0.12, delta=0.01)
        self.assertAlmostEqual(after[0], before[0], delta=0.01)
        self.assertGreaterEqual(len(self.link.sent), 2)  # one request could not hold it


if __name__ == '__main__':
    unittest.main()
