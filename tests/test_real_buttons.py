"""Every dashboard button of the real robot, run through robot_agent's own plan runner on the real service (FakeLink).

Disarmed, a button that moves is refused with a clear message and the link is untouched; a read-only button works.
Armed, no button moves any joint more than one clipped step or past a profile limit, and none fails with a message that
says nothing. Nothing here can reach a robot (see tests/real_buttons.py).
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helpers next to the tests, also under -m unittest
from real_buttons import BENT, ROOT, RealButtonsTest, moves_joints, real_buttons  # noqa: E402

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
        self.assertTrue(real_buttons())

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
    """A profile that states no finger angles has undriven grippers, and the skills say so in their own words.

    The SG2 profile used to be that profile; it now assumes the URDF limits, so the test runs on a copy with the two angles null."""

    @classmethod
    def setUpClass(cls):
        data = yaml.safe_load((ROOT / 'profile' / 'ffw_sg2.yaml').read_text())
        for key in ('joint_at_open_rad', 'joint_at_closed_rad'):
            data['hardware_facts']['grippers'][key]['value'] = None  # unknown again
        cls.profile_dir = tempfile.mkdtemp(prefix='sg2_no_fingers_')
        (Path(cls.profile_dir) / 'ffw_sg2.yaml').write_text(yaml.safe_dump(data))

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
class DrivenGrippers(RealButtonsTest):
    """With the SG2 profile's assumed finger angles (URDF limits) the service drives the grippers, one clipped step at a time."""

    def test_grip_close_sends_clipped_finger_steps_until_closed(self):
        from aiworker_robot.skills.grip import grip  # noqa: PLC0415
        self.arm()
        out = grip(None, arm='left', inputs='close')
        self.assertNotIn('not driven', out['msg'])
        self.assertTrue(out['isdone'], out)  # the skill asks again, step by step (job B1)
        self.assertIn('gripper_l_joint1', self.link.sent[0].joints)  # the finger joint was commanded
        first = self.link.sent[0].points[-1].positions['gripper_l_joint1']
        self.assertAlmostEqual(first, 0.1, places=6)  # from open (0.0) the first step is one 0.1 rad step towards closed (1.1)
        self.assertAlmostEqual(self.link.positions['gripper_l_joint1'], 1.1, places=6)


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

    def test_a_nudge_larger_than_the_clip_is_made_in_clipped_steps(self):
        from aiworker_robot.skills.head import moveh  # noqa: PLC0415
        self.arm()
        out = moveh(None, drz=20)  # 0.349 rad: more than the 0.1 rad clip, so the skill asks again (job B1)
        self.assertTrue(out['isdone'], out)
        self.assertAlmostEqual(self.link.positions['head_joint2'], -0.1 + 0.34907, places=4)
        self.assertEqual(len(self.link.sent), 4)  # 0.1 + 0.1 + 0.1 + 0.049 rad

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

    def test_no_button_moves_a_joint_past_a_limit_or_sends_a_command_of_more_than_one_clipped_step(self):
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
                self.assert_every_command_inside_the_clip(before, message)  # a button is several commands now, each one clipped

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
