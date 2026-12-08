"""Job SL1: a systematic odometry error of the sim base (`odom_bias`), so that a SLAM run has a drift to correct.

`odom_noise` of BA1 is white noise on every step: over thousands of ticks it averages out (a 1 % noise brought the odometry of the
mapping run's loop back to the start within about 1 mm), so it proves nothing about scan matching. `odom_bias=(linear, angular)` scales every odometry step by 1 + that
fraction, like a wheel radius or a turn that is a few percent off. Default (0, 0) = exact: BA1's behaviour is unchanged.
Needs the sim python (mujoco) and the robot model; else it skips (same scene as tests/test_base_mujoco.py).
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import math
import time
import unittest

from tests import test_base_mujoco as base


@unittest.skipUnless(base.READY, 'needs the sim python (mujoco) and the robot model of sim/third_party')
class BiasedOdometry(unittest.TestCase):
    bias = (0.1, 0.2)

    def setUp(self):
        from aiworker_robot.real.mujoco_link import MujocoLink  # noqa: PLC0415  (needs mujoco)
        self.link = MujocoLink(base.PROFILE, base.WALL_SCENE, odom_bias=self.bias)
        self.link.open()
        self.addCleanup(self.link.close)

    def drive(self, vx, wz, seconds):
        self.link.send_base_velocity(vx, 0.0, wz, seconds)
        time.sleep(seconds + 0.3)

    def test_a_straight_drive_reads_ten_percent_too_long_and_the_body_moved_the_true_distance(self):
        self.drive(-0.2, 0.0, 1.5)
        odom, truth = self.link.base_pose(), self.link.true_base_pose()
        self.assertAlmostEqual(odom.x, truth.x * 1.1, delta=0.01)
        self.assertGreater(abs(truth.x), 0.25)  # it did move

    def test_a_turn_reads_twenty_percent_too_much_and_the_scan_follows_the_truth(self):
        self.drive(0.0, 0.2, 2.0)
        odom, truth = self.link.base_pose(), self.link.true_base_pose()
        self.assertAlmostEqual(odom.yaw, truth.yaw * 1.2, delta=0.01)
        self.assertGreater(truth.yaw, 0.3)
        scan = self.link.scan()  # the lidar sees the real world: the wall ahead (x = 1.0) is now seen turned by the TRUE yaw
        self.assertAlmostEqual(scan.ranges[base.index_of(-truth.yaw)], base.WALL_AHEAD_X, delta=0.05)


@unittest.skipUnless(base.READY, 'needs the sim python (mujoco) and the robot model of sim/third_party')
class NoBiasIsExact(unittest.TestCase):
    def test_the_default_bias_is_zero_and_the_odometry_equals_the_truth(self):
        from aiworker_robot.real.mujoco_link import MujocoLink  # noqa: PLC0415
        link = MujocoLink(base.PROFILE, base.WALL_SCENE)
        link.open()
        self.addCleanup(link.close)
        link.send_base_velocity(-0.2, 0.0, 0.3, 1.0)
        time.sleep(1.3)
        odom, truth = link.base_pose(), link.true_base_pose()
        self.assertTrue(math.isclose(odom.x, truth.x, abs_tol=1e-9) and math.isclose(odom.yaw, truth.yaw, abs_tol=1e-9))


if __name__ == '__main__':
    unittest.main()
