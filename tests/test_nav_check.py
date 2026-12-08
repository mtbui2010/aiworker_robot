"""Job NV1, pure part 3: the numbers of a navigation run (what nav_check.py reports), from samples of the base service's state."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import math
import unittest

from aiworker_robot.nav import nav_check
from aiworker_robot.nav.nav_check import Sample


def line(count, dx=0.05, start=0.0, near=2.0):
    """`count` samples one second apart, the base driving +x at dx m/s from `start`."""
    return [Sample(t=float(i), x=start + dx * i, y=0.0, yaw=0.0, speed=dx if i else 0.0, near=near) for i in range(count)]


class Summary(unittest.TestCase):
    def test_path_length_duration_and_top_speed(self):
        summary = nav_check.summarize(line(11))
        self.assertAlmostEqual(summary['path_m'], 0.5)
        self.assertEqual(summary['duration_s'], 10.0)
        self.assertAlmostEqual(summary['max_speed_m_s'], 0.05)

    def test_the_closest_the_lidar_saw_something_is_kept(self):
        samples = line(5)
        samples[3] = Sample(3.0, 0.15, 0.0, 0.0, 0.05, near=0.43)
        self.assertEqual(nav_check.summarize(samples)['min_near_m'], 0.43)

    def test_no_return_in_range_is_not_a_distance(self):
        samples = [Sample(0.0, 0.0, 0.0, 0.0, 0.0, near=None), Sample(1.0, 0.0, 0.0, 0.0, 0.0, near=None)]
        self.assertIsNone(nav_check.summarize(samples)['min_near_m'])

    def test_an_empty_run_is_an_empty_summary_not_a_crash(self):
        self.assertEqual(nav_check.summarize([])['path_m'], 0.0)


class AfterAnEvent(unittest.TestCase):
    def test_how_far_the_base_went_after_the_event(self):
        samples = line(11)  # drives the whole time
        self.assertAlmostEqual(nav_check.moved_after(samples, 5.0), 0.25)

    def test_a_base_that_stopped_at_the_event_moved_nothing_after_it(self):
        samples = line(6) + [Sample(float(t), 0.25, 0.0, 0.0, 0.0, 2.0) for t in range(6, 12)]
        self.assertAlmostEqual(nav_check.moved_after(samples, 5.0), 0.0)

    def test_the_time_it_took_to_stand_still(self):
        samples = line(6) + [Sample(6.0, 0.28, 0.0, 0.0, 0.02, 2.0)] + [Sample(float(t), 0.28, 0.0, 0.0, 0.0, 2.0) for t in range(7, 12)]
        self.assertEqual(nav_check.stopped_within(samples, 5.0), 2.0)  # the first sample at rest after the event at t = 5 is t = 7

    def test_a_base_that_never_stands_still_says_so(self):
        self.assertIsNone(nav_check.stopped_within(line(11), 5.0))


class Reading(unittest.TestCase):
    def test_a_base_state_body_becomes_a_sample(self):
        body = {'pose': {'x': 1.0, 'y': -0.5, 'yaw': 0.3}, 'velocity': {'vx': 0.03, 'vy': 0.04, 'wz': 0.0},
                'nearest_obstacle': {'distance_m': 0.9, 'bearing_rad': 0.0}}
        sample = nav_check.sample_of(body, 12.0)
        self.assertEqual((sample.t, sample.x, sample.y, sample.yaw, sample.near), (12.0, 1.0, -0.5, 0.3, 0.9))
        self.assertAlmostEqual(sample.speed, 0.05)

    def test_no_obstacle_in_range_gives_none(self):
        body = {'pose': {'x': 0, 'y': 0, 'yaw': 0}, 'velocity': {'vx': 0, 'vy': 0, 'wz': 0}, 'nearest_obstacle': None}
        self.assertIsNone(nav_check.sample_of(body, 0.0).near)


class Verdicts(unittest.TestCase):
    def test_a_run_that_reached_its_goal(self):
        verdict = nav_check.judge_reach((2.6, -1.1, 0.0), Sample(1.0, 2.55, -1.12, 0.05, 0.0, 1.0))
        self.assertTrue(verdict['reached'])
        self.assertAlmostEqual(verdict['error_m'], math.hypot(0.05, 0.02))

    def test_a_run_that_stopped_short(self):
        verdict = nav_check.judge_reach((2.6, -1.1, 0.0), Sample(1.0, 1.4, -1.1, 0.0, 0.0, 1.0))
        self.assertFalse(verdict['reached'])
        self.assertAlmostEqual(verdict['error_m'], 1.2)

    def test_the_way_to_end_a_run_is_stop_or_disarm(self):
        self.assertEqual(sorted(nav_check.HOWS), ['disarm', 'stop'])  # the e-stop latches a file shared by services on this host: not tried live


if __name__ == '__main__':
    unittest.main()
