"""The grasp facts of the SG2 (job B2): the profile's hardware_facts.grasp replaces the defaults of configs/grasp.json, the BG2 keeps them.

The SG2's tool frame has +z pointing back up the arm (the fingers open toward -z), the pads sit 2 cm "behind" the tool point along
that axis and the arms reach the bench items only with the fingers nearly horizontal, from a stance of their own (`grasp_ready`).
All of it is data of the profile (`assumed`, with a ref); the skills have no robot name.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import math
import os
import unittest
from pathlib import Path
from unittest import mock

import yaml
from body_needed import needs_body

from aiworker_robot.skills import _grasp, _robot_data
from aiworker_robot.skills._rotation import euler_deg_from_quat, quat_from_euler_deg

PROFILE = 'AIWORKER_PROFILE'
ROOT = Path(__file__).resolve().parents[1]


def facts_of(profile):
    """_grasp.facts() with AIWORKER_PROFILE=profile (None: the variable is not set)."""
    env = {k: v for k, v in os.environ.items() if k != PROFILE}
    if profile:
        env[PROFILE] = profile
    with mock.patch.dict(os.environ, env, clear=True):
        return _grasp.facts()


@needs_body
class OwnFactsReplaceTheDefaults(unittest.TestCase):
    def test_the_bg2_has_none_so_its_facts_are_the_file_as_it_was(self):
        data = facts_of('ffw_bg2')  # D1: named, a variable that is not set means the SG2 now
        self.assertEqual(data['tool_down_deg'], [180.0, 0.0, 0.0])  # the tool frame the code always assumed
        self.assertIsNone(data['grip_centre_in_tool_m'])  # the BG2's rule: a horizontal shift of pad_offset_m
        self.assertEqual(data['stance']['pose'], 'pick_ready')
        self.assertEqual(data['pitch_deg_candidates'], [0, 30, 45, 60, 75])
        self.assertNotIn('grasp_depth_m', data['objects']['pick_cube'])

    def test_the_sg2_states_its_own_tool_frame_pads_stance_and_pitches(self):
        data = facts_of('ffw_sg2')
        self.assertEqual(data['tool_down_deg'], [0, 0, 0])
        self.assertEqual(data['grip_centre_in_tool_m'], [0.0, 0.0, 0.0])  # job BLK: was 0.02, which the 0.6 kg block could not be lifted with
        self.assertEqual(data['stance'], {'lift_joint': 'lift_joint', 'pose': 'grasp_ready', 'lift_travel_m': 0.0, 'lift_pick_m': -0.5})
        self.assertEqual(data['pitch_deg_candidates'], [75, 90])

    def test_one_key_of_one_object_is_replaced_and_the_rest_of_it_stays(self):
        cube = facts_of('ffw_sg2')['objects']['pick_cube']
        self.assertEqual(cube['grasp_depth_m'], 0.015)  # the SG2's
        self.assertEqual((cube['width_m'], cube['top_m'], cube['colour']), (0.04, 0.02, 'red'))  # the scene's, from grasp.json

    def test_every_fact_the_sg2_adds_says_where_it_comes_from(self):
        text = (ROOT / 'profile' / 'ffw_sg2.yaml').read_text()
        tree = yaml.safe_load(text)['hardware_facts']['grasp']

        def leaves(node):
            if isinstance(node, dict) and 'value' in node:
                yield node
            elif isinstance(node, dict):
                for child in node.values():
                    yield from leaves(child)
        found = list(leaves(tree))
        self.assertGreaterEqual(len(found), 8)
        for fact in found:
            self.assertEqual(fact['source'], 'assumed', fact)  # nothing of it was measured on the robot
            self.assertTrue(fact['ref'], fact)

    def test_the_stance_pose_exists_inside_the_limits_with_the_right_arm_the_mirror_of_the_left(self):
        with mock.patch.dict(os.environ, {PROFILE: 'ffw_sg2'}):
            pose = _robot_data.pose('grasp_ready')
            for joint, value in pose.items():
                low, high = _robot_data.limits(joint)
                self.assertTrue(low <= value <= high, joint)
            for index, sign in enumerate((1, -1, -1, 1, -1, 1, -1), start=1):  # joints 2, 3, 5 and 7 change sign
                self.assertAlmostEqual(pose['arm_r_joint%d' % index], sign * pose['arm_l_joint%d' % index], places=6)

    def test_a_robot_without_a_readable_profile_keeps_the_defaults(self):
        with mock.patch.dict(os.environ, {PROFILE: 'no_such_robot'}):
            self.assertEqual(_grasp.facts()['tool_down_deg'], [180.0, 0.0, 0.0])





class ToolPoint(unittest.TestCase):
    """The tool point that puts the middle of the finger pads at a point."""

    def test_the_bg2_rule_is_the_old_horizontal_shift(self):
        data = {'grip_centre_in_tool_m': None, 'pad_offset_m': 0.012}
        angles = _grasp.tool_down(60, (180.0, 0.0, 0.0))
        self.assertEqual(_grasp.tool_point([0.5, 0.1, 0.8], angles, data), _grasp.over_pads([0.5, 0.1, 0.8], angles, 0.012))
        self.assertEqual(_grasp.grip_rise(angles, data), 0.0)

    def test_tool_down_tilts_forward_from_the_robots_own_down(self):
        self.assertEqual(_grasp.tool_down(75), [180.0, -75.0, 0.0])  # the BG2's, as the code always had
        self.assertEqual(_grasp.tool_down(75, (0, 0, 0)), [0, -75, 0])

    def test_with_the_whole_offset_the_pads_are_where_the_tool_axis_says(self):
        data = {'grip_centre_in_tool_m': [0.0, 0.0, 0.02]}
        # straight down (the SG2's frame: z up): the pads are 2 cm above the tool point, so the tool point is 2 cm lower
        self.assertEqual([round(v, 6) for v in _grasp.tool_point([0.5, 0.1, 0.8], [0, 0, 0], data)], [0.5, 0.1, 0.78])
        # horizontal (pitch 90, tool z pointing back): the pads are 2 cm behind the tool point, so the tool point is 2 cm ahead
        self.assertEqual([round(v, 6) for v in _grasp.tool_point([0.5, 0.1, 0.8], [0, -90, 0], data)], [0.52, 0.1, 0.8])
        self.assertAlmostEqual(_grasp.grip_rise([0, 0, 0], data), 0.02)
        self.assertAlmostEqual(_grasp.grip_rise([0, -90, 0], data), 0.0)

    def test_the_offset_follows_the_rotation_of_the_euler_angles_the_arm_pose_skill_reports(self):
        data = {'grip_centre_in_tool_m': [0.01, 0.02, 0.03]}
        angles = [10.0, -75.0, 20.0]
        quat = quat_from_euler_deg(*angles)
        again = euler_deg_from_quat(quat)  # what the service gives back after a move: the same rotation
        for first, second in zip(_grasp.tool_point([0, 0, 0], angles, data), _grasp.tool_point([0, 0, 0], again, data)):
            self.assertAlmostEqual(first, second, places=9)
        self.assertAlmostEqual(math.dist([0, 0, 0], _grasp.tool_point([0, 0, 0], angles, data)), math.hypot(0.01, 0.02, 0.03))


if __name__ == '__main__':
    unittest.main()
