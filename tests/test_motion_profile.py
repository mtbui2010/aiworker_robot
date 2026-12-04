"""The profile facts the motion skills and robot_body's motion layer rely on (speed caps, gripper mapping, head names)."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import math
import unittest
from pathlib import Path

import yaml
from body_needed import needs_body

from aiworker_robot import profile

PROFILE = Path(__file__).resolve().parents[1] / 'profile' / 'ffw_bg2.yaml'


def joints():
    """{name: joint dict} of the robot_body section."""
    return {joint['name']: joint for joint in yaml.safe_load(PROFILE.read_text())['joints']}


class MaxVelocityFacts(unittest.TestCase):
    def test_every_joint_states_a_positive_assumed_speed_cap_with_a_note(self):
        for name, joint in joints().items():
            fact = joint.get('max_velocity')
            self.assertIsNotNone(fact, name)  # the motion layer refuses a joint without one
            self.assertGreater(fact['value'], 0, name)
            self.assertEqual(fact['source'], 'assumed', name)  # nobody measured these
            self.assertTrue(fact['ref'].strip(), name)

    def test_the_caps_are_conservative(self):
        for name, joint in joints().items():
            self.assertIsNotNone(joint.get('max_velocity'), name)
            top = 0.05 if joint['unit'] == 'm' else 0.5  # m/s for the lift, rad/s for the rest
            self.assertLessEqual(joint['max_velocity']['value'], top, name)

    @needs_body
    def test_the_motion_layer_accepts_a_move_of_every_joint(self):
        from robot_body.profile import load_profile
        from robot_body.service.motion import MotionManager
        robot = load_profile(PROFILE)
        goal = MotionManager(robot).submit(robot.names(), [0.0] * len(robot.names()))
        self.assertEqual(goal.state, 'running')


class SkillFacts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = profile.load('ffw_bg2')

    def test_gripper_joint_positions_for_open_and_closed_are_assumed(self):
        for key, expected in (('joint_at_open_rad', 0.0), ('joint_at_closed_rad', 1.1)):
            fact = profile.get_fact(self.facts, 'grippers.' + key)
            self.assertIsNotNone(fact, key)
            self.assertEqual((fact['value'], fact['source']), (expected, 'assumed'), key)

    def test_named_head_positions_are_inside_the_joint_limits(self):
        limits = joints()
        for axis, joint_name in (('pitch', 'head_joint1'), ('yaw', 'head_joint2')):
            fact = profile.get_fact(self.facts, 'head.%s_positions_deg' % axis)
            self.assertIsNotNone(fact, axis)
            self.assertEqual(fact['source'], 'assumed')
            low, high = (limits[joint_name][key]['value'] for key in ('lower', 'upper'))
            for name, degrees in fact['value'].items():
                self.assertTrue(low <= math.radians(degrees) <= high, '%s %s' % (axis, name))


if __name__ == '__main__':
    unittest.main()
