"""The `move_base` skill and the base buttons, on the real service with a FakeLink that has a base: nothing here can reach a robot."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import json
import math
import time
import unittest
from pathlib import Path
from unittest import mock

from real_fixture import RealServiceTest

from aiworker_robot.configs import real_pack
from aiworker_robot.skills import base as base_skill
from aiworker_robot.skills._motion_client import MotionClient

CONFIGS = Path(__file__).resolve().parents[1] / 'aiworker_robot' / 'configs' / 'common'
LIMITS = {'max_linear_m_s': 0.1, 'max_angular_rad_s': 0.2}


class Steps(unittest.TestCase):
    """The plan of a move: pure."""

    def test_a_translation_is_cut_into_steps_of_at_most_a_second_at_the_cap(self):
        steps = base_skill._steps({'dx': 0.25, 'dy': 0.0, 'drz': 0.0}, LIMITS, 1.0)
        self.assertEqual(len(steps), 3)
        for (vx, vy, wz), seconds in steps:
            self.assertAlmostEqual(vx, 0.1)
            self.assertEqual((vy, wz), (0.0, 0.0))
            self.assertLessEqual(seconds, 1.0 + 1e-9)
        self.assertAlmostEqual(sum(0.1 * seconds for _, seconds in steps), 0.25)

    def test_a_diagonal_keeps_its_direction_and_the_speed_over_the_ground_at_the_cap(self):
        (vx, vy, wz), seconds = base_skill._steps({'dx': 0.03, 'dy': 0.04, 'drz': 0.0}, LIMITS, 1.0)[0]
        self.assertAlmostEqual(math.hypot(vx, vy), 0.1)
        self.assertAlmostEqual(vy / vx, 4 / 3)
        self.assertAlmostEqual(seconds, 0.5)

    def test_a_turn_is_planned_at_the_angular_cap_and_a_right_turn_is_negative(self):
        steps = base_skill._steps({'dx': 0.0, 'dy': 0.0, 'drz': -15.0}, LIMITS, 1.0)
        self.assertEqual(len(steps), 2)  # 0.26 rad at 0.2 rad/s is 1.3 s
        self.assertTrue(all(velocity == (0.0, 0.0, -0.2) for velocity, _ in steps))
        self.assertAlmostEqual(sum(0.2 * seconds for _, seconds in steps), math.radians(15))

    def test_speed_scales_the_caps_down(self):
        (vx, _, _), seconds = base_skill._steps({'dx': 0.05, 'dy': 0.0, 'drz': 0.0}, LIMITS, 0.5)[0]
        self.assertAlmostEqual(vx, 0.05)
        self.assertAlmostEqual(seconds, 1.0)

    def test_translation_comes_before_the_turn(self):
        steps = base_skill._steps({'dx': 0.05, 'dy': 0.0, 'drz': 5.0}, LIMITS, 1.0)
        self.assertEqual([velocity[2] != 0.0 for velocity, _ in steps], [False, True])


class MoveBase(RealServiceTest):
    base = True

    def setUp(self):
        super().setUp()
        self.assertTrue(self.api.arm()['success'])

    def test_a_small_forward_move_runs_inside_the_caps_and_is_measured(self):
        result = base_skill.move_base(dx=0.05)
        self.assertTrue(result['isdone'], result)
        self.assertAlmostEqual(result['moved']['dx'], 0.05, delta=0.012)
        self.assertAlmostEqual(self.link.base_pose().x, 0.05, delta=0.012)
        for vx, vy, wz, duration in self.link.base_commands:
            self.assertLessEqual(math.hypot(vx, vy), 0.1 + 1e-9)
            self.assertLessEqual(duration, 0.3 + 1e-9)

    def test_back_left_and_right_go_the_right_way(self):
        result = base_skill.move_base(dx=-0.03, dy=0.03)
        self.assertTrue(result['isdone'], result)
        pose = self.link.base_pose()
        self.assertAlmostEqual(pose.x, -0.03, delta=0.012)
        self.assertAlmostEqual(pose.y, 0.03, delta=0.012)

    def test_a_turn_turns_left_with_a_positive_angle(self):
        result = base_skill.move_base(drz=5.0)
        self.assertTrue(result['isdone'], result)
        self.assertAlmostEqual(math.degrees(self.link.base_pose().yaw), 5.0, delta=1.5)
        self.assertAlmostEqual(result['moved']['drz'], 5.0, delta=1.5)

    def test_a_move_in_several_steps_adds_up(self):
        result = base_skill.move_base(dx=0.12)  # two steps of 0.6 s at the cap
        self.assertTrue(result['isdone'], result)
        self.assertAlmostEqual(result['moved']['dx'], 0.12, delta=0.02)

    def test_a_disarmed_service_refuses_and_the_skill_says_so(self):
        self.api.disarm()
        result = base_skill.move_base(dx=0.05)
        self.assertFalse(result['isdone'])
        self.assertIn('disarmed', result['msg'])
        self.assertEqual(self.link.base_commands, [])

    def test_a_wall_ahead_ends_the_move_with_the_lidar_stop_and_how_far_it_got(self):
        self.link.add_wall(0.45, -0.5, 0.5)
        result = base_skill.move_base(dx=0.2)
        self.assertFalse(result['isdone'])
        self.assertEqual(result['code'], 'blocked')
        self.assertIn('lidar stop', result['msg'])
        self.assertLess(result['moved']['dx'], 0.12)

    def test_bad_arguments_are_refused_before_the_service_is_asked(self):
        for kwargs in ({}, {'dx': math.nan}, {'dx': 'far'}, {'dx': 2.0}, {'dx': 0.8, 'dy': 0.8}, {'drz': 120.0}, {'dx': 0.05, 'speed': 0},
                       {'dx': 0.05, 'speed': 2}, {'dx': 0.05, 'dz': 1}):
            result = base_skill.move_base(**kwargs)
            self.assertFalse(result['isdone'], kwargs)
            self.assertEqual(result['code'], 'software', kwargs)
        self.assertEqual(self.link.base_commands, [])

    def test_the_agents_stop_between_steps_ends_the_skill_and_says_how_far(self):
        with mock.patch.object(base_skill, 'cancel_requested', side_effect=[False, True]):
            result = base_skill.move_base(dx=0.12)  # two equal steps of 0.06 m: the stop is seen before the second
        self.assertFalse(result['isdone'])
        self.assertEqual(result['code'], 'cancelled')
        self.assertAlmostEqual(result['moved']['dx'], 0.06, delta=0.015)

    def test_the_agents_stop_during_a_step_cancels_the_service_move(self):
        started = time.monotonic()
        with mock.patch.object(MotionClient, '_cancel_requested', lambda self: time.monotonic() - started > 0.3):
            result = base_skill.move_base(dx=0.1)  # a one second step
        self.assertFalse(result['isdone'])
        self.assertIn('canceled', result['msg'])
        self.assertLess(time.monotonic() - started, 0.9)
        self.assertEqual(self.link.base_pose().vx, 0.0)


class Registration(unittest.TestCase):
    def test_the_skill_exists_only_in_real_mode_and_is_declared_in_the_real_manifest(self):
        self.assertIn('move_base', real_pack.REAL_SKILL_CONFIGS)
        env = {real_pack.REAL_ENV: '1'}
        self.assertIn('move_base', {s['name'] for s in real_pack.manifest_data(env)['skills']})
        self.assertNotIn('move_base', {s['name'] for s in real_pack.manifest_data({})['skills']})  # the sim's pack is unchanged

    def test_the_base_buttons_are_in_the_real_set_only_and_use_small_steps(self):
        real = json.loads((CONFIGS / 'buttons.json').read_text())
        groups = {g['id'] for g in json.loads((CONFIGS / 'button_groups.json').read_text())}
        base = {b['id']: b['plan'] for b in real if b['group'] == 'base'}
        self.assertIn('base', groups)
        self.assertEqual(set(base.values()), {'move_base::dx=0.2', 'move_base::dx=-0.2', 'move_base::dy=0.2', 'move_base::dy=-0.2',
                                              'move_base::drz=15', 'move_base::drz=-15', 'robot_stop::'})  # small steps and Stop
        sim = json.loads((CONFIGS / 'buttons.json').read_text())
        self.assertNotIn('base', {b['group'] for b in sim})  # the BG2 set is untouched
        self.assertNotIn('base', {g['id'] for g in json.loads((CONFIGS / 'button_groups.json').read_text())})


if __name__ == '__main__':
    unittest.main()
