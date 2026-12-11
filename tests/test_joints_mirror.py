"""make joints-mirror: the other arm's joints from one arm's, by the sign rule of docs/arm_poses.md."""
import unittest

from aiworker_robot import joints_mirror as jm

READY_LEFT = [54.58, 40.4, 25.68, -136.27, 29.89, 10.98, -28.54]
READY_RIGHT = [54.58, -40.4, -25.68, -136.27, -29.89, 10.98, 28.54]  # the taught ready pose of the right arm


class JointsMirrorTest(unittest.TestCase):
    def test_left_to_right_gives_the_taught_right_arm(self):
        self.assertEqual(jm.mirror(READY_LEFT), READY_RIGHT)

    def test_right_to_left_gives_the_left_arm_back(self):
        self.assertEqual(jm.mirror(READY_RIGHT), READY_LEFT)

    def test_zero_stays_zero_without_a_minus_sign(self):
        self.assertEqual(str(jm.mirror([0] * 7)), str([0.0] * 7))

    def test_parse_accepts_commas_spaces_and_brackets(self):
        self.assertEqual(jm.parse_joints('[1, 2,3 4 5,6,7]'), [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0])

    def test_parse_refuses_a_wrong_count(self):
        with self.assertRaises(ValueError):
            jm.parse_joints('1,2,3')

    def test_report_from_right_names_the_left_arm_as_the_result(self):
        lines = jm.report(READY_RIGHT, 'right', 'deg')
        self.assertTrue(lines[1].startswith('left (deg, mirrored)'))
        self.assertIn("'left': [54.58, 40.4,", lines[2])


if __name__ == '__main__':
    unittest.main()
