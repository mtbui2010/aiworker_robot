"""The base half of the Link contract (aiworker_robot/real/link.py: BaseLink), checked on FakeLink and on MujocoLink with ONE suite.

A base command is a velocity with a duration: the base follows it, then stops by itself. FakeLink is a point that integrates
the velocity on the link's (fake) clock; MujocoLink is the SG2 scene with a kinematic base body (no wheel physics) that collides
with the scene and sees it with a fake lidar. What only MujocoLink does (the wall, the lidar rays, the odometry noise) is in
the classes below the contract. MujocoLink needs the sim python and the robot model; without them its classes skip.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import math
import os
import sys
import threading
import time
import unittest
from pathlib import Path

os.environ.setdefault('MUJOCO_GL', 'egl')  # headless rendering; set before mujoco is imported
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'sim' / 'scripts'))  # scene_loader

from aiworker_robot.real.base import SCAN_COUNT
from aiworker_robot.real.link import BaseLink, FakeLink, LinkError, RosLink
from aiworker_robot.real.profile import load_real_profile

try:
    import mujoco  # noqa: F401
    import scene_loader
    READY = scene_loader.models_available()
except ImportError:  # the system python has no mujoco
    READY = False

PROFILE = load_real_profile('ffw_sg2')
WALL_SCENE = str(Path(__file__).resolve().parent / 'data' / 'sg2_wall_scene')  # no .xml: the loader adds it


class BaseContract:
    """The tests of a base; a subclass makes the link and says how time passes for it."""

    def make_link(self):
        raise NotImplementedError

    def elapse(self, seconds):
        """Let `seconds` of the link's time pass (a fake clock jumps, the sim runs in real time)."""
        raise NotImplementedError

    def setUp(self):
        self.link = self.make_link()
        self.link.open()
        self.addCleanup(self.link.close)

    def pose(self):
        return self.link.base_pose()

    def test_a_link_with_a_base_says_so_and_is_a_roslink(self):
        self.assertTrue(self.link.has_base())
        self.assertIsInstance(self.link, RosLink)
        self.assertIsInstance(self.link, BaseLink)

    def test_it_starts_at_rest_at_the_origin_with_a_fresh_stamp(self):
        state = self.pose()
        self.assertAlmostEqual(state.x, 0.0, delta=0.001)
        self.assertAlmostEqual(state.y, 0.0, delta=0.001)
        self.assertAlmostEqual(state.yaw, 0.0, delta=0.001)
        self.assertEqual((state.vx, state.vy, state.wz), (0.0, 0.0, 0.0))
        self.assertLess(self.link.now() - state.stamp, 0.5)

    def test_the_odometry_equals_the_integrated_command(self):
        self.link.send_base_velocity(0.1, 0.0, 0.0, 1.0)
        self.elapse(1.3)
        state = self.pose()
        self.assertAlmostEqual(state.x, 0.1, delta=0.012)
        self.assertAlmostEqual(state.y, 0.0, delta=0.005)
        self.assertEqual((state.vx, state.vy, state.wz), (0.0, 0.0, 0.0))  # the duration is over: it stopped by itself

    def test_the_command_stops_by_itself_after_its_duration_the_watchdog(self):
        self.link.send_base_velocity(0.1, 0.0, 0.0, 0.3)  # nobody renews it
        self.elapse(1.2)
        first = self.pose().x
        self.assertAlmostEqual(first, 0.03, delta=0.012)  # 0.3 s of 0.1 m/s, not more
        self.elapse(0.5)
        self.assertAlmostEqual(self.pose().x, first, delta=0.002)

    def test_a_running_command_reports_its_velocity(self):
        self.link.send_base_velocity(0.0, 0.05, 0.1, 5.0)
        self.elapse(0.2)
        state = self.pose()
        self.assertEqual((state.vx, state.vy, state.wz), (0.0, 0.05, 0.1))

    def test_stop_base_stops_it_at_once(self):
        self.link.send_base_velocity(0.1, 0.0, 0.0, 5.0)
        self.elapse(0.4)
        self.link.stop_base()
        stopped = self.pose()
        self.elapse(0.4)
        self.assertAlmostEqual(self.pose().x, stopped.x, delta=0.002)
        self.assertGreater(stopped.x, 0.02)  # it did move before
        self.assertEqual(self.pose().vx, 0.0)

    def test_a_newer_command_replaces_the_older_one(self):
        self.link.send_base_velocity(0.1, 0.0, 0.0, 5.0)
        self.link.send_base_velocity(0.0, 0.1, 0.0, 0.5)
        self.elapse(1.2)
        state = self.pose()
        self.assertAlmostEqual(state.y, 0.05, delta=0.012)
        self.assertLess(abs(state.x), 0.015)  # the first command never ran for long

    def test_the_base_is_omnidirectional_it_moves_sideways_without_turning(self):
        self.link.send_base_velocity(0.0, 0.1, 0.0, 1.0)
        self.elapse(1.3)
        state = self.pose()
        self.assertAlmostEqual(state.y, 0.1, delta=0.012)
        self.assertAlmostEqual(state.yaw, 0.0, delta=0.01)

    def test_a_turn_integrates_the_yaw(self):
        self.link.send_base_velocity(0.0, 0.0, 0.5, 1.0)
        self.elapse(1.3)
        self.assertAlmostEqual(self.pose().yaw, 0.5, delta=0.02)

    def test_velocities_are_in_the_base_frame_so_after_a_turn_forward_is_the_new_heading(self):
        self.link.send_base_velocity(0.0, 0.0, 1.0, 1.0)
        self.elapse(1.3)
        before = self.pose()
        self.link.send_base_velocity(0.1, 0.0, 0.0, 1.0)
        self.elapse(1.3)
        after = self.pose()
        self.assertAlmostEqual(after.x - before.x, 0.1 * math.cos(before.yaw), delta=0.015)
        self.assertAlmostEqual(after.y - before.y, 0.1 * math.sin(before.yaw), delta=0.015)

    def test_a_bad_command_is_refused_before_anything_moves(self):
        for bad in ((math.nan, 0.0, 0.0, 1.0), (0.0, math.inf, 0.0, 1.0), (0.0, 0.0, 0.0, 0.0), (0.0, 0.0, 0.0, -1.0),
                    (0.0, 0.0, 0.0, math.inf), (True, 0.0, 0.0, 1.0), ('0.1', 0.0, 0.0, 1.0)):
            with self.assertRaises(LinkError, msg=bad):
                self.link.send_base_velocity(*bad)
        self.assertEqual(self.pose().x, 0.0)

    def test_the_scan_is_the_merged_scan_layout_with_a_fixed_ray_count(self):
        first, second = self.link.scan(), self.link.scan()
        self.assertEqual(len(first.ranges), SCAN_COUNT)
        self.assertEqual(len(second.ranges), SCAN_COUNT)
        self.assertEqual((first.frame, first.angle_min, first.angle_increment, first.range_min, first.range_max),
                         ('base_link', -math.pi, 0.006544985, 0.05, 20.0))
        self.assertTrue(all(first.range_min <= r <= first.range_max for r in first.ranges))
        self.assertLess(self.link.now() - first.stamp, 0.5)


class FakeBase(BaseContract, unittest.TestCase):
    def make_link(self):
        return FakeLink(PROFILE.joint_names(), base=True)

    def elapse(self, seconds):
        self.link.advance(seconds)

    def test_a_fake_link_without_a_base_has_none_and_refuses_cleanly(self):
        link = FakeLink(PROFILE.joint_names())
        self.assertFalse(link.has_base())
        with self.assertRaises(LinkError):
            link.send_base_velocity(0.1, 0.0, 0.0, 1.0)
        with self.assertRaises(LinkError):
            link.scan()
        link.stop_base()  # stopping what is not there is not an error

    def test_a_wall_of_points_shows_in_the_scan_at_its_distance(self):
        self.link.add_wall(0.7, -0.5, 0.5)
        scan = self.link.scan()
        ahead = scan.ranges[SCAN_COUNT // 2]  # bearing ~0
        self.assertAlmostEqual(ahead, 0.7, delta=0.01)

    def test_the_scan_ages_when_the_lidar_stops_publishing(self):
        self.link.freeze_scan()
        self.link.advance(3.0)
        self.assertGreater(self.link.now() - self.link.scan().stamp, 2.5)


@unittest.skipUnless(READY, 'needs the sim python (mujoco) and the robot model of sim/third_party')
class MujocoBase(BaseContract, unittest.TestCase):
    def make_link(self):
        from aiworker_robot.real.mujoco_link import MujocoLink  # noqa: PLC0415  (needs mujoco)
        return MujocoLink(PROFILE, WALL_SCENE)

    def elapse(self, seconds):
        time.sleep(seconds)

    def test_moving_the_base_does_not_disturb_the_arm_joints(self):
        before = self.link.sample().positions
        self.link.send_base_velocity(0.1, 0.0, 0.3, 1.0)
        self.elapse(1.3)
        after = self.link.sample().positions
        for name, value in before.items():
            self.assertAlmostEqual(after[name], value, delta=0.01, msg=name)

    def test_readers_in_other_threads_are_safe_while_the_base_moves(self):
        failures = []

        def read():
            try:
                for _ in range(100):
                    self.link.base_pose()
                    self.link.scan()
            except Exception as err:  # noqa: BLE001  (the test says what broke)
                failures.append(repr(err))

        readers = [threading.Thread(target=read) for _ in range(3)]
        self.link.send_base_velocity(0.1, 0.0, 0.0, 2.0)
        for reader in readers:
            reader.start()
        for reader in readers:
            reader.join(30)
        self.assertEqual(failures, [])
        self.assertTrue(self.link.connected())


if __name__ == '__main__':
    unittest.main()
