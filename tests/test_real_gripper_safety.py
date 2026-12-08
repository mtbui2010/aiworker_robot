"""The SG2 finger angles are `assumed` (URDF limits, never measured): on the robot's own link a gripper command is refused.

On a sim link (FakeLink, MujocoLink) the grippers move; on the real link (Ros2Link, `HARDWARE` true) the service refuses a
gripper command, with the reason, unless the profile says `allow_assumed_limits: true` or states the finger angles as
`sourced`. The same rule robot_body's hardware backend applies to an assumed limit. Nothing here can reach a robot.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import tempfile
import unittest
from pathlib import Path

import yaml

from aiworker_robot.real.api import RealApi
from aiworker_robot.real.link import FakeLink
from aiworker_robot.real.profile import load_real_profile
from aiworker_robot.real.ros2_link import Ros2Link

ROOT = Path(__file__).resolve().parents[1]
FACTS = ('opening_mm', 'joint_at_open_rad', 'joint_at_closed_rad')


class HardwareFakeLink(FakeLink):
    """A fake that says it is the robot's own link, as Ros2Link does."""

    HARDWARE = True


def profile_copy(allow=False, source=None):
    """The loaded SG2 profile with allow_assumed_limits changed and, when `source` is given, that source on the three gripper facts.

    The SG2 profile itself states the finger angles as `sourced` since the measurement of 2026-12-09
    (docs/sg2_gripper_measurement.md); the refusal tests ask for `source='assumed'` to keep testing the rule."""
    data = yaml.safe_load((ROOT / 'profile' / 'ffw_sg2.yaml').read_text())
    data['allow_assumed_limits'] = allow
    if source:
        for key in FACTS:
            data['hardware_facts']['grippers'][key]['source'] = source
    folder = tempfile.mkdtemp(prefix='sg2_gripper_safety_')
    (Path(folder) / 'ffw_sg2.yaml').write_text(yaml.safe_dump(data))
    return load_real_profile('ffw_sg2', folder)


class GripperOnTheRobot(unittest.TestCase):
    def service(self, profile, link_class):
        link = link_class(profile.joint_names())
        api = RealApi(profile, link, watchdog=False)
        self.addCleanup(api.close)
        self.assertTrue(api.arm()['success'])
        return api, link

    def close_gripper(self, api):
        return api.command('gripper', 'move', {'name': 'left', 'width': 0.05})

    def test_the_sg2_finger_angles_are_sourced_from_the_measurement_and_the_profile_does_not_allow_assumed_limits(self):
        profile = profile_copy()
        self.assertFalse(profile.gripper_assumed)  # measured on the robot 2026-12-09: docs/sg2_gripper_measurement.md
        self.assertFalse(profile.allow_assumed_limits)  # still off: an assumed angle would be refused, a sourced one needs no switch

    def test_an_assumed_finger_angle_still_makes_the_profile_assumed(self):
        self.assertTrue(profile_copy(source='assumed').gripper_assumed)

    def test_the_robots_own_link_is_marked_and_the_sim_links_are_not(self):
        self.assertTrue(Ros2Link.HARDWARE)
        self.assertFalse(FakeLink.HARDWARE)
        from aiworker_robot.real.link import RosLink  # noqa: PLC0415
        self.assertFalse(RosLink.HARDWARE)  # the default: a link is not the robot until it says so

    def test_a_gripper_command_is_refused_on_the_robots_link_and_nothing_is_sent(self):
        api, link = self.service(profile_copy(source='assumed'), HardwareFakeLink)
        result = self.close_gripper(api)
        self.assertEqual((result.status, result.code), ('rejected', 'software'))
        self.assertIn('assumed', result.msg)
        self.assertIn('allow_assumed_limits', result.msg)  # the way to switch it on is in the reason
        self.assertEqual(link.sent, [])

    def test_the_sim_link_moves_the_gripper(self):
        api, link = self.service(profile_copy(), FakeLink)
        result = api.command('gripper', 'move', {'name': 'left', 'width': 0.1})
        self.assertIn(result.status, ('succeeded', 'aborted'), result.msg)  # moves (a clipped step is aborted, not refused)
        self.assertEqual(len(link.sent), 1)

    def test_the_profile_can_allow_assumed_limits_and_then_the_robots_gripper_moves(self):
        api, link = self.service(profile_copy(allow=True, source='assumed'), HardwareFakeLink)
        result = api.command('gripper', 'move', {'name': 'left', 'width': 0.1})
        self.assertNotEqual(result.status, 'rejected', result.msg)
        self.assertEqual(len(link.sent), 1)

    def test_finger_angles_that_are_sourced_need_no_switch(self):
        api, link = self.service(profile_copy(source='sourced'), HardwareFakeLink)
        self.assertNotEqual(self.close_gripper(api).status, 'rejected')
        self.assertEqual(len(link.sent), 1)

    def test_the_arm_joints_are_not_held_back_by_the_gripper_rule(self):
        api, link = self.service(profile_copy(), HardwareFakeLink)
        result = api.command('joints', 'move', {'targets': {'arm_l_joint1': 0.05}})
        self.assertEqual(result.status, 'succeeded', result.msg)

    def test_the_refusal_does_not_change_the_state_report(self):
        api, link = self.service(profile_copy(), HardwareFakeLink)
        self.assertEqual(set(api.state()['gripper']), {'left', 'right'})  # still read: only a command is refused


if __name__ == '__main__':
    unittest.main()
