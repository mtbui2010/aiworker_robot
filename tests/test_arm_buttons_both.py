"""The group Arm R is a copy of Arm L for the right arm, and the group Arm moves both arms at once (the two plans joined by `&&`, which the
plan engine runs in parallel). Pure files: no network, no ROS, no robot."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import json
import unittest
from pathlib import Path

CONFIGS = Path(__file__).resolve().parents[1] / 'aiworker_robot' / 'configs' / 'common'
BOTH = 'a3bb33c0'  # the id of the dashboard group named "Arm"


class ArmButtons(unittest.TestCase):
    def setUp(self):
        self.buttons = json.loads((CONFIGS / 'buttons.json').read_text())

    def group(self, group_id):
        return [b for b in self.buttons if b['group'] == group_id]

    def test_arm_r_has_the_labels_the_order_and_the_plans_of_arm_l_for_the_right_arm(self):
        left, right = self.group('arm_l'), self.group('arm_r')
        self.assertEqual([b['label'] for b in right], [b['label'] for b in left])
        self.assertEqual([b['plan'] for b in right], [b['plan'].replace('"left"', '"right"') for b in left])

    def test_arm_r_keeps_the_ids_it_had(self):
        ids = {b['id'] for b in self.group('arm_r')}
        self.assertTrue({'r_joints', 'r_pose', 'r_ready', 'r_up', 'r_down', 'r_to_left', 'r_to_right', 'r_forward', 'r_backward',
                         'r_tool_minus', 'r_tool_plus'} <= ids)

    def test_every_button_of_the_group_arm_moves_both_arms_in_parallel(self):
        both = self.group(BOTH)
        self.assertGreaterEqual(len(both), 11)
        for button in both:
            with self.subTest(button=button['label']):
                steps = button['plan'].split('&&')
                self.assertEqual(len(steps), 2)
                self.assertIn('arm="left"', steps[0])
                self.assertEqual(steps[1], steps[0].replace('"left"', '"right"'))

    def test_the_group_arm_has_the_same_moves_as_arm_l_but_the_state_buttons(self):
        both = {b['label'] for b in self.group(BOTH)}
        moves = {b['label'] for b in self.group('arm_l')} - {'joints', 'pose'}  # reading the joints or the pose is one arm at a time
        self.assertEqual(both, moves)

    def test_no_button_id_is_repeated(self):
        ids = [b['id'] for b in self.buttons]
        self.assertEqual(len(ids), len(set(ids)))


if __name__ == '__main__':
    unittest.main()
