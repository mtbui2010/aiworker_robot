"""The pure rules of the base: speed caps (clipped and reported), the lidar stop sector, the scan layout, the profile facts."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import math
import unittest

from aiworker_robot import profile as facts
from aiworker_robot.real.base import (SCAN_COUNT, SCAN_INCREMENT, BaseConfig, BaseConfigError, BaseScan, clip_velocity,
                                      nearest_ahead, scan_of_points)
from aiworker_robot.real.profile import load_real_profile

CONFIG = BaseConfig()


def scan_with(bearing, distance):
    """A scan with ONE return of `distance` m at `bearing` rad (the rest free)."""
    return scan_of_points([(distance * math.cos(bearing), distance * math.sin(bearing))], (0.0, 0.0, 0.0), 0.0)


class Defaults(unittest.TestCase):
    def test_the_owner_numbers(self):
        self.assertEqual((CONFIG.max_linear_m_s, CONFIG.max_angular_rad_s, CONFIG.watchdog_s, CONFIG.stop_distance_m),
                         (0.1, 0.2, 0.3, 0.4))

    def test_a_bad_number_stops_the_start(self):
        for field in ('max_linear_m_s', 'max_angular_rad_s', 'watchdog_s', 'stop_distance_m', 'max_duration_s'):
            for bad in (0.0, -1.0, math.nan, math.inf):
                with self.assertRaises(BaseConfigError, msg=(field, bad)):
                    BaseConfig(**{field: bad})

    def test_the_renewal_must_come_before_the_watchdog(self):
        with self.assertRaises(BaseConfigError):
            BaseConfig(watchdog_s=0.3, poll_s=0.3)

    def test_the_profile_states_the_same_numbers_as_assumed_facts_with_a_ref(self):
        tree = facts.load('ffw_sg2')
        for name, value in (('max_linear_m_s', 0.1), ('max_angular_rad_s', 0.2), ('watchdog_s', 0.3), ('stop_distance_m', 0.4)):
            fact = facts.get_fact(tree, 'base.limits.' + name)
            self.assertEqual((fact['value'], fact['source']), (value, 'assumed'), name)
            self.assertTrue(fact['ref'], name)
        self.assertEqual(facts.value(tree, 'capabilities'), ['arms_bimanual', 'lift', 'gripper_parallel'])  # base_motion stays off

    def test_the_real_profile_carries_them_and_the_config_reads_them(self):
        profile = load_real_profile('ffw_sg2')
        self.assertEqual(BaseConfig.from_facts(profile.base_limits), CONFIG)
        self.assertEqual(BaseConfig.from_facts({'max_linear_m_s': 0.05}).max_linear_m_s, 0.05)
        self.assertEqual(BaseConfig.from_facts(None), CONFIG)


class Caps(unittest.TestCase):
    def test_a_velocity_inside_the_caps_is_untouched(self):
        clipped = clip_velocity(CONFIG, 0.06, -0.08, 0.2)
        self.assertEqual((clipped.vx, clipped.vy, clipped.wz, clipped.notes), (0.06, -0.08, 0.2, ()))

    def test_a_fast_translation_is_cut_with_its_direction_kept_and_says_so(self):
        clipped = clip_velocity(CONFIG, 0.3, 0.4, 0.0)  # 0.5 m/s towards (3, 4)
        self.assertAlmostEqual(math.hypot(clipped.vx, clipped.vy), 0.1)
        self.assertAlmostEqual(clipped.vx / clipped.vy, 0.75)
        self.assertEqual(len(clipped.notes), 1)
        self.assertIn('0.500', clipped.notes[0])
        self.assertIn('cap 0.100', clipped.notes[0])

    def test_a_fast_turn_is_cut_with_its_sign_kept_and_says_so(self):
        for wz in (1.0, -1.0):
            clipped = clip_velocity(CONFIG, 0.0, 0.0, wz)
            self.assertEqual(clipped.wz, math.copysign(0.2, wz))
            self.assertIn('turn rate', clipped.notes[0])

    def test_both_cuts_are_reported(self):
        self.assertEqual(len(clip_velocity(CONFIG, 1.0, 0.0, 1.0).notes), 2)


class Sector(unittest.TestCase):
    def test_a_return_ahead_stops_a_forward_move_only(self):
        scan = scan_with(0.0, 0.3)
        self.assertAlmostEqual(nearest_ahead(CONFIG, scan, 0.1, 0.0, 0.0)[0], 0.3, places=6)
        self.assertEqual(nearest_ahead(CONFIG, scan, -0.1, 0.0, 0.0)[0], None)  # backing away from it
        self.assertEqual(nearest_ahead(CONFIG, scan, 0.0, 0.1, 0.0)[0], None)  # sideways, 90 deg off the return

    def test_the_direction_of_motion_is_the_direction_of_the_velocity_not_the_nose(self):
        scan = scan_with(math.pi / 2, 0.3)  # to the left
        self.assertAlmostEqual(nearest_ahead(CONFIG, scan, 0.0, 0.1, 0.0)[0], 0.3, places=6)
        self.assertEqual(nearest_ahead(CONFIG, scan, 0.1, 0.0, 0.0)[0], None)

    def test_a_rotation_looks_at_the_whole_scan(self):
        for bearing in (0.0, math.pi / 2, math.pi, -2.5):
            self.assertIsNotNone(nearest_ahead(CONFIG, scan_with(bearing, 0.3), 0.0, 0.0, 0.2)[0], bearing)

    def test_the_nearest_return_of_the_sector_wins(self):
        scan = scan_of_points([(0.5, 0.0), (0.3, 0.05)], (0.0, 0.0, 0.0), 0.0)
        self.assertAlmostEqual(nearest_ahead(CONFIG, scan, 0.1, 0.0, 0.0)[0], math.hypot(0.3, 0.05), places=6)


class ScanLayout(unittest.TestCase):
    def test_the_layout_is_the_merged_scan_of_the_robot(self):
        scan = scan_of_points([], (0.0, 0.0, 0.0), 1.5)
        self.assertEqual(len(scan.ranges), SCAN_COUNT)
        self.assertEqual((scan.angle_min, scan.angle_increment, scan.range_min, scan.range_max, scan.frame),
                         (-math.pi, 0.006544985, 0.05, 20.0, 'base_link'))
        body = scan.to_dict()
        self.assertAlmostEqual(body['angle_max'], -math.pi + (SCAN_COUNT - 1) * SCAN_INCREMENT)
        self.assertEqual(set(body), {'frame', 'angle_min', 'angle_max', 'angle_increment', 'range_min', 'range_max',
                                     'ranges', 't'})
        self.assertEqual(set(body['ranges']), {20.0})  # nothing hit: range_max

    def test_a_point_lands_on_the_ray_of_its_bearing_from_the_pose(self):
        scan = scan_of_points([(1.0, 1.0)], (1.0, 0.0, math.pi / 2), 0.0)  # straight ahead of a robot that faces +y
        (bearing, distance), = scan.hits()
        self.assertAlmostEqual(bearing, 0.0, delta=SCAN_INCREMENT)
        self.assertAlmostEqual(distance, 1.0)

    def test_a_scan_object_knows_its_angles(self):
        scan = BaseScan(tuple([20.0] * SCAN_COUNT), 0.0)
        self.assertAlmostEqual(scan.angle_of(SCAN_COUNT // 2), 0.0, delta=SCAN_INCREMENT)


if __name__ == '__main__':
    unittest.main()
