"""Job NV1, pure part 2: the goal pose of a NavigateToPose request and how near the base ended. No ROS, no container."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import math
import unittest

from aiworker_robot.nav import goal


class Quaternion(unittest.TestCase):
    def test_yaw_zero_is_the_identity(self):
        self.assertEqual(goal.yaw_to_quaternion(0.0), (0.0, 0.0, 0.0, 1.0))

    def test_a_quarter_turn_left(self):
        _, _, z, w = goal.yaw_to_quaternion(math.pi / 2)
        self.assertAlmostEqual(z, math.sqrt(0.5))
        self.assertAlmostEqual(w, math.sqrt(0.5))

    def test_it_is_a_unit_quaternion_and_the_yaw_comes_back(self):
        for yaw in (-3.0, -1.0, 0.3, 1.57, 3.1):
            x, y, z, w = goal.yaw_to_quaternion(yaw)
            self.assertAlmostEqual(x * x + y * y + z * z + w * w, 1.0)
            self.assertAlmostEqual(goal.quaternion_to_yaw(x, y, z, w), yaw)

    def test_a_yaw_beyond_pi_wraps(self):
        self.assertAlmostEqual(goal.quaternion_to_yaw(*goal.yaw_to_quaternion(math.pi + 0.5)), -math.pi + 0.5)


class GoalPose(unittest.TestCase):
    def test_a_goal_is_a_pose_in_the_map_frame(self):
        pose = goal.goal_pose(2.6, -1.1, 0.5)
        self.assertEqual(pose['frame_id'], 'map')
        self.assertEqual((pose['x'], pose['y'], pose['z']), (2.6, -1.1, 0.0))
        self.assertAlmostEqual(goal.quaternion_to_yaw(*pose['orientation']), 0.5)

    def test_a_goal_that_is_not_a_finite_number_is_refused(self):
        for bad in (float('nan'), float('inf')):
            for args in ((bad, 0, 0), (0, bad, 0), (0, 0, bad)):
                with self.assertRaises(ValueError):
                    goal.goal_pose(*args)

    def test_a_goal_far_outside_any_room_is_refused(self):
        with self.assertRaises(ValueError):
            goal.goal_pose(1000.0, 0.0, 0.0)


class Error(unittest.TestCase):
    def test_distance_and_the_shortest_turn(self):
        distance, turn = goal.pose_error((1.0, 1.0, 0.0), (1.3, 1.4, 0.2))
        self.assertAlmostEqual(distance, 0.5)
        self.assertAlmostEqual(turn, 0.2)

    def test_the_turn_goes_the_short_way_round_pi(self):
        _, turn = goal.pose_error((0.0, 0.0, math.pi - 0.1), (0.0, 0.0, -math.pi + 0.1))
        self.assertAlmostEqual(abs(turn), 0.2)

    def test_reached_means_within_015_m_and_02_rad(self):
        self.assertTrue(goal.reached(0.149, 0.199))
        self.assertFalse(goal.reached(0.151, 0.0))
        self.assertFalse(goal.reached(0.0, 0.201))

    def test_the_default_tolerances_are_the_ones_of_the_job(self):
        self.assertEqual((goal.XY_TOLERANCE_M, goal.YAW_TOLERANCE_RAD), (0.15, 0.2))


class Args(unittest.TestCase):
    def test_the_command_line_takes_x_y_yaw_in_radians(self):
        args = goal.parse_args(['2.6', '-1.1', '1.57'])
        self.assertEqual((args.x, args.y, args.yaw), (2.6, -1.1, 1.57))
        self.assertEqual(args.frame, 'map')

    def test_degrees_are_a_flag_not_a_guess(self):
        args = goal.parse_args(['0', '0', '90', '--degrees'])
        self.assertAlmostEqual(args.yaw, math.pi / 2)


if __name__ == '__main__':
    unittest.main()
