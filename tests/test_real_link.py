"""The ROS layer behind RosLink (FakeLink, the goal Ros2Link builds) and the pure safety rules."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import math
import unittest

from aiworker_robot.real.link import FakeLink, TrajectoryPoint
from aiworker_robot.real.ros2_link import action_name, goal_fields
from aiworker_robot.real.safety import SafetyConfig, SafetyConfigError

JOINTS = ['a', 'b']


class FakeLinkBehaviour(unittest.TestCase):
    def test_an_instant_goal_moves_the_state_and_succeeds(self):
        link = FakeLink(JOINTS)
        goal = link.send_trajectory('c', ['a'], [TrajectoryPoint({'a': 0.5}, 1.0)])
        self.assertEqual(goal.wait(1).status, 'succeeded')
        self.assertEqual(link.sample().positions['a'], 0.5)

    def test_a_held_goal_stays_open_until_cancelled(self):
        link = FakeLink(JOINTS)
        link.mode = 'hold'
        goal = link.send_trajectory('c', ['a'], [TrajectoryPoint({'a': 0.5}, 1.0)])
        self.assertIsNone(goal.wait(0.01))
        link.cancel_all()
        self.assertEqual(goal.wait(1).status, 'canceled')
        self.assertEqual(link.sample().positions['a'], 0.0)

    def test_the_clock_can_be_moved_and_a_frozen_state_ages(self):
        link = FakeLink(JOINTS)
        link.freeze()
        stamp = link.sample().stamp
        link.advance(3.0)
        self.assertAlmostEqual(link.now() - link.sample().stamp, 3.0, delta=0.5)
        self.assertEqual(link.sample().stamp, stamp)

    def test_a_link_that_is_down_has_no_sample(self):
        link = FakeLink(JOINTS)
        link.up = False
        self.assertFalse(link.connected())


class RosGoal(unittest.TestCase):
    """What Ros2Link sends, without ROS: names, positions and times of the trajectory."""

    def test_action_name_is_the_controller_action(self):
        self.assertEqual(action_name('arm_l_controller'), '/arm_l_controller/follow_joint_trajectory')

    def test_goal_fields_follow_the_joint_order_and_split_the_time(self):
        points = [TrajectoryPoint({'b': 2.0, 'a': 1.0}, 1.25), TrajectoryPoint({'a': 3.0, 'b': 4.0}, 2.5)]
        names, rows = goal_fields(['a', 'b'], points)
        self.assertEqual(names, ['a', 'b'])
        self.assertEqual(rows, [([1.0, 2.0], 1, 250000000), ([3.0, 4.0], 2, 500000000)])

    def test_a_point_that_misses_a_joint_is_refused(self):
        with self.assertRaises(ValueError):
            goal_fields(['a', 'b'], [TrajectoryPoint({'a': 1.0}, 1.0)])

    def test_a_non_finite_position_or_time_is_refused(self):
        for bad in (TrajectoryPoint({'a': math.nan}, 1.0), TrajectoryPoint({'a': 1.0}, math.inf),
                    TrajectoryPoint({'a': 1.0}, 0.0)):
            with self.assertRaises(ValueError):
                goal_fields(['a'], [bad])


class Config(unittest.TestCase):
    def test_the_defaults_are_the_contract_ones(self):
        config = SafetyConfig()
        self.assertEqual((config.step_rad, config.step_m, config.max_speed_rad_s, config.stale_s),
                         (0.1, 0.02, 0.3, 1.0))

    def test_zero_negative_and_non_finite_limits_are_refused(self):
        for field in ('step_rad', 'step_m', 'max_speed_rad_s', 'max_speed_m_s', 'stale_s'):
            for bad in (0.0, -1.0, math.nan, math.inf):
                with self.assertRaises(SafetyConfigError, msg=(field, bad)):
                    SafetyConfig(**{field: bad})
