"""Every dashboard button of the real robot, run through robot_agent's own plan runner on the real service (FakeLink).

Disarmed, a button that moves is refused with a clear message and the link is untouched; a read-only button works.
Armed, no button moves any joint more than one clipped step or past a profile limit, and none fails with a message that
says nothing. Nothing here can reach a robot (see tests/real_buttons.py).
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helpers next to the tests, also under -m unittest
from real_buttons import BENT, RealButtonsTest, moves_joints, real_buttons  # noqa: E402

try:
    import robot_agent  # noqa: F401
    HAVE_ROBOT_AGENT = True
except ImportError:  # the system python has no robot_agent: these tests skip
    HAVE_ROBOT_AGENT = False
CLEAR_WORDS = ('disarmed', 'not driven', 'unknown pose')  # what a refusal of an unavailable button says
NOT_SAID = ('joint state has no', 'Traceback', 'Exception')  # a mysterious failure


@unittest.skipUnless(HAVE_ROBOT_AGENT, 'needs robot_agent (python of env sym)')
class DisarmedButtons(RealButtonsTest):
    def test_the_service_starts_disarmed_and_every_button_is_known_to_the_registry(self):
        self.assertFalse(self.api.safety()['armed'])
        self.assertEqual(len(real_buttons()), 42)

    def test_a_motion_button_is_refused_with_a_clear_message_and_the_link_is_untouched(self):
        for button in real_buttons():
            if not moves_joints(button):
                continue
            with self.subTest(button=button['id']):
                self.reset(armed=False)
                done, results = self.press(button)
                message = ' '.join(str(result.get('msg')) for result in results)
                self.assertFalse(done, message)
                self.assertTrue(any(word in message for word in CLEAR_WORDS), message)
                self.assertEqual(self.link.sent, [])
                self.assertTrue(all(value == 0.0 for value in self.link.positions.values()), self.link.positions)

    def test_a_read_only_button_works_and_sends_nothing(self):
        for button in real_buttons():
            if moves_joints(button) or button['id'] == 'safety_arm':
                continue
            with self.subTest(button=button['id']):
                self.reset(armed=False)
                done, results = self.press(button)
                self.assertTrue(done, results)
                self.assertEqual(self.link.sent, [])

    def test_the_arm_button_arms(self):
        arm = next(button for button in real_buttons() if button['id'] == 'safety_arm')
        done, results = self.press(arm)
        self.assertTrue(done, results)
        self.assertTrue(self.api.safety()['armed'])


@unittest.skipUnless(HAVE_ROBOT_AGENT, 'needs robot_agent (python of env sym)')
class UndrivenGrippers(RealButtonsTest):
    """The SG2 profile states no finger angles: its grippers are not driven, and the skills say so in their own words."""

    def test_grip_gives_the_services_reason_and_never_a_joint_state_complaint(self):
        from aiworker_robot.skills.grip import grip  # noqa: PLC0415
        self.arm()
        out = grip(None, arm='left', inputs='open')
        self.assertFalse(out['isdone'], out)
        self.assertIn('not driven', out['msg'])
        self.assertNotIn('joint state has no', out['msg'])
        self.assertEqual(self.link.sent, [])

    def test_grip_disarmed_says_disarmed(self):
        from aiworker_robot.skills.grip import grip  # noqa: PLC0415
        out = grip(None, arm='right', inputs='close')
        self.assertFalse(out['isdone'], out)
        self.assertIn('disarmed', out['msg'])

    def test_init_arm_refuses_before_moving_anything_and_says_why(self):
        from aiworker_robot.skills.init import init_arm  # noqa: PLC0415
        self.arm()
        out = init_arm(None)
        self.assertFalse(out['isdone'], out)
        self.assertIn('not driven', out['msg'])
        self.assertNotIn('joint state has no', out['msg'])
        self.assertEqual(self.link.sent, [])


@unittest.skipUnless(HAVE_ROBOT_AGENT, 'needs robot_agent (python of env sym)')
class HeadNudge(RealButtonsTest):
    """moveh dry / drz: degrees added to where the head is now, so one press is a step that fits the clip."""

    start_from = {'head_joint1': 0.2, 'head_joint2': -0.1}

    def test_dry_and_drz_are_added_to_the_measured_angles(self):
        from aiworker_robot.skills.head import moveh  # noqa: PLC0415
        self.arm()
        out = moveh(None, dry=3, drz=-2)
        self.assertTrue(out['isdone'], out)
        self.assertAlmostEqual(self.link.positions['head_joint1'], 0.2 + 0.05236, places=4)
        self.assertAlmostEqual(self.link.positions['head_joint2'], -0.1 - 0.03491, places=4)

    def test_a_nudge_larger_than_the_clip_is_clipped_and_reported_as_not_done(self):
        from aiworker_robot.skills.head import moveh  # noqa: PLC0415
        self.arm()
        out = moveh(None, drz=20)
        self.assertFalse(out['isdone'], out)
        self.assertIn('step limited', out['msg'])
        self.assertAlmostEqual(self.link.positions['head_joint2'], 0.0, places=4)  # -0.1 + the 0.1 rad step

    def test_an_absolute_and_a_relative_angle_of_one_axis_are_refused(self):
        from aiworker_robot.skills.head import moveh  # noqa: PLC0415
        self.arm()
        out = moveh(None, ry=5, dry=3)
        self.assertFalse(out['isdone'], out)
        self.assertIn('either', out['msg'])
        self.assertEqual(self.link.sent, [])

    def test_the_manifest_declares_them(self):
        from aiworker_robot.configs import real_pack  # noqa: PLC0415
        skill = next(item for item in real_pack.manifest_data({})['skills'] if item['name'] == 'moveh')
        self.assertTrue({'dry', 'drz'} <= set(skill['params']['properties']))


class ArmedButtonsCheck:
    """The armed checks, run from two starting states (the subclasses): a joint of the link stays inside its limits."""

    def test_no_button_moves_a_joint_past_a_limit_or_by_more_than_one_clipped_step(self):
        for button in real_buttons():
            with self.subTest(button=button['id']):
                self.reset(armed=True)
                before = dict(self.link.positions)
                done, results = self.press(button)
                message = ' '.join(str(result.get('msg')) for result in results)
                self.assertTrue(message.strip(), results)  # a button always says something
                for joint, value in self.link.positions.items():
                    lower, upper = self.profile.limits(joint)
                    self.assertTrue(lower - 1e-9 <= value <= upper + 1e-9, (joint, value))
                    self.assertLessEqual(abs(value - before[joint]), self.limit_of_step(joint) + 1e-9, (joint, message))

    def test_a_button_that_fails_says_why_and_never_in_a_mysterious_way(self):
        for button in real_buttons():
            with self.subTest(button=button['id']):
                self.reset(armed=True)
                done, results = self.press(button)
                message = ' '.join(str(result.get('msg')) for result in results)
                if not done:
                    for word in NOT_SAID:
                        self.assertNotIn(word, message)

    def test_a_read_only_button_sends_nothing_and_the_stop_and_status_work_armed(self):
        for button in real_buttons():
            if moves_joints(button):
                continue
            with self.subTest(button=button['id']):
                self.reset(armed=True)
                done, results = self.press(button)
                self.assertTrue(done, results)
                self.assertEqual(self.link.sent, [])


@unittest.skipUnless(HAVE_ROBOT_AGENT, 'needs robot_agent (python of env sym)')
class ArmedButtonsAtStartup(ArmedButtonsCheck, RealButtonsTest):
    """The SG2 starts with every joint at 0 (its startup pose)."""


@unittest.skipUnless(HAVE_ROBOT_AGENT, 'needs robot_agent (python of env sym)')
class ArmedButtonsWithBentElbows(ArmedButtonsCheck, RealButtonsTest):
    """The arms bent at the elbow: the straight lines are not at a singularity."""

    start_from = BENT


if __name__ == '__main__':
    unittest.main()
