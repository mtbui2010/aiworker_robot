"""What only the SG2 in MuJoCo does for its base: the kinematic body collides with the scene, the fake lidar sees it, the odometry.

The scene is tests/data/sg2_wall_scene.xml: the robot at the origin facing +x on an empty floor, a wall ahead (face at x = 1.0 m)
and a wall to the left (face at y = 1.5 m). Needs the sim python (mujoco) and the robot model of sim/third_party; else it skips.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import math
import os
import sys
import time
import unittest
from pathlib import Path

os.environ.setdefault('MUJOCO_GL', 'egl')  # headless rendering; set before mujoco is imported
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'sim' / 'scripts'))  # scene_loader

from aiworker_robot.real.base import SCAN_COUNT, SCAN_INCREMENT
from aiworker_robot.real.profile import load_real_profile

try:
    import mujoco
    import scene_loader
    READY = scene_loader.models_available()
except ImportError:  # the system python has no mujoco
    READY = False

PROFILE = load_real_profile('ffw_sg2')
WALL_SCENE = str(Path(__file__).resolve().parent / 'data' / 'sg2_wall_scene')
WALL_AHEAD_X, WALL_LEFT_Y = 1.0, 1.5  # the faces of the two walls


def index_of(bearing):
    """The ray of a scan that looks along `bearing` rad."""
    return round((bearing + math.pi) / SCAN_INCREMENT) % SCAN_COUNT


@unittest.skipUnless(READY, 'needs the sim python (mujoco) and the robot model of sim/third_party')
class MujocoBaseTest(unittest.TestCase):
    odom_noise = 0.0

    def setUp(self):
        from aiworker_robot.real.mujoco_link import MujocoLink  # noqa: PLC0415  (needs mujoco)
        self.link = MujocoLink(PROFILE, WALL_SCENE, odom_noise=self.odom_noise, seed=7)
        self.link.open()
        self.addCleanup(self.link.close)

    def drive(self, vx, vy, wz, seconds):
        """Drive for `seconds` and wait until the command is over; the link does not judge speeds, the service does."""
        self.link.send_base_velocity(vx, vy, wz, seconds)
        time.sleep(seconds + 0.3)

    def robot_wall_penetration(self):
        """The deepest overlap (m) between a geom of the robot and a wall geom, 0 when none touches."""
        world, deepest = self.link.world, 0.0
        with world.lock:
            model, data = world.model, world.data
            mujoco.mj_forward(model, data)
            for i in range(data.ncon):
                contact = data.contact[i]
                names = {model.geom(contact.geom1).name, model.geom(contact.geom2).name}
                if names & {'wall_ahead', 'wall_left'}:
                    deepest = max(deepest, -contact.dist)
        return deepest


class Wall(MujocoBaseTest):
    def test_the_base_stops_at_the_wall_ahead_and_says_what_it_hit(self):
        self.drive(0.5, 0.0, 0.0, 4.0)  # 2 m of travel asked, the wall is 1 m away
        state = self.link.base_pose()
        self.assertGreater(state.x, 0.1)  # it moved
        self.assertLess(state.x, WALL_AHEAD_X - 0.15)  # the robot has a body: it stops well before the wall's face
        self.assertIn('wall_ahead', state.blocked)
        self.assertEqual((state.vx, state.vy, state.wz), (0.0, 0.0, 0.0))
        self.assertLess(self.robot_wall_penetration(), 0.002)

    def test_a_fast_base_does_not_tunnel_through_the_wall(self):
        self.drive(2.0, 0.0, 0.0, 2.0)  # 4 m of travel asked at 20 mm per tick
        self.assertLess(self.link.base_pose().x, WALL_AHEAD_X)
        self.assertLess(self.robot_wall_penetration(), 0.002)

    def test_the_wall_to_the_left_stops_a_sideways_move_too(self):
        self.drive(0.0, 0.5, 0.0, 5.0)
        state = self.link.base_pose()
        self.assertGreater(state.y, 0.1)
        self.assertLess(state.y, WALL_LEFT_Y - 0.1)
        self.assertIn('wall_left', state.blocked)

    def test_backing_away_from_the_wall_is_free_and_clears_the_block(self):
        self.drive(0.5, 0.0, 0.0, 4.0)
        stuck = self.link.base_pose().x
        self.drive(-0.1, 0.0, 0.0, 1.0)
        state = self.link.base_pose()
        self.assertLess(state.x, stuck - 0.05)
        self.assertEqual(state.blocked, '')

    def test_the_open_floor_does_not_block(self):
        self.drive(-0.5, 0.0, 0.0, 1.0)  # backwards: nothing there
        self.assertAlmostEqual(self.link.base_pose().x, -0.5, delta=0.05)
        self.assertEqual(self.link.base_pose().blocked, '')

    def test_the_body_really_moved_the_cameras_and_the_arms_come_with_it(self):
        world = self.link.world
        with world.lock:
            before = world.data.body('arm_l_link7').xpos.copy()
        self.drive(-0.5, 0.0, 0.0, 1.0)
        time.sleep(0.2)
        with world.lock:
            after = world.data.body('arm_l_link7').xpos.copy()
        self.assertAlmostEqual(after[0] - before[0], -0.5, delta=0.06)
        self.assertAlmostEqual(after[1] - before[1], 0.0, delta=0.02)


class Lidar(MujocoBaseTest):
    def test_the_wall_ahead_is_at_its_distance_from_the_base_origin(self):
        scan = self.link.scan()
        self.assertAlmostEqual(scan.ranges[index_of(0.0)], WALL_AHEAD_X, delta=0.02)

    def test_the_wall_to_the_left_is_at_its_distance(self):
        scan = self.link.scan()
        self.assertAlmostEqual(scan.ranges[index_of(math.pi / 2)], WALL_LEFT_Y, delta=0.02)

    def test_a_diagonal_ray_follows_the_geometry(self):
        scan = self.link.scan()
        self.assertAlmostEqual(scan.ranges[index_of(math.radians(30))], WALL_AHEAD_X / math.cos(math.radians(30)), delta=0.03)

    def test_rays_away_from_both_walls_see_nothing_so_the_robot_does_not_see_itself(self):
        scan = self.link.scan()
        free = [i for i in range(SCAN_COUNT) if scan.angle_of(i) < math.radians(-66) or scan.angle_of(i) > math.radians(146)]
        self.assertGreater(len(free), 300)
        near = [(round(scan.angle_of(i), 2), scan.ranges[i]) for i in free if scan.ranges[i] < scan.range_max]
        self.assertEqual(near, [])

    def test_the_wall_has_no_holes_between_the_two_lidars(self):
        scan = self.link.scan()
        for bearing in range(-50, 51, 2):  # the wall ahead covers -63 .. +63 deg; look well inside it
            self.assertLess(scan.ranges[index_of(math.radians(bearing))], 2.0, bearing)

    def test_the_scan_follows_the_base_it_moves_closer_the_wall_gets_nearer(self):
        before = self.link.scan().ranges[index_of(0.0)]
        self.drive(0.2, 0.0, 0.0, 1.0)
        after = self.link.scan().ranges[index_of(0.0)]
        self.assertAlmostEqual(before - after, 0.2, delta=0.03)

    def test_a_turn_turns_the_scan(self):
        self.drive(0.0, 0.0, 1.0, 0.5)  # about 0.5 rad to the left
        yaw = self.link.base_pose().yaw
        scan = self.link.scan()
        self.assertGreater(yaw, 0.3)
        # the base turned in place, so the point of the wall that was dead ahead (1.0 m) is now seen `yaw` to the right of the nose
        self.assertAlmostEqual(scan.ranges[index_of(-yaw)], WALL_AHEAD_X, delta=0.03)


@unittest.skipUnless(READY, 'needs the sim python (mujoco) and the robot model of sim/third_party')
class SceneLoader(unittest.TestCase):
    """The loader's change: the welded SG2 base is a mocap body that stays where the weld put it until a link moves it."""

    def test_the_sg2_base_is_a_mocap_body_at_the_weld_pose(self):
        model, data = scene_loader.load_scene('sg2/workbench_pick_place')
        self.assertEqual(model.nmocap, 1)
        self.assertEqual(model.body_mocapid[model.body('base_link').id], 0)
        self.assertEqual(list(data.mocap_pos[0]), [0.0, 0.0, scene_loader.BASE_WELD_Z])
        self.assertEqual(list(data.mocap_quat[0]), [1.0, 0.0, 0.0, 0.0])

    def test_the_bg2_scenes_have_no_mocap_body(self):
        model, _ = scene_loader.load_scene('workbench_pick_place')
        self.assertEqual(model.nmocap, 0)

    def test_a_moved_mocap_base_takes_the_whole_robot_with_it(self):
        model, data = scene_loader.load_scene('sg2/workbench_pick_place')
        before = data.body('arm_l_link7').xpos.copy()
        data.mocap_pos[0][0] += 0.3
        mujoco.mj_forward(model, data)
        self.assertAlmostEqual(data.body('arm_l_link7').xpos[0] - before[0], 0.3, places=6)


@unittest.skipUnless(READY, 'needs the sim python (mujoco) and the robot model of sim/third_party')
class LidarMounts(unittest.TestCase):
    """A model that DOES have the lidar bodies is read from the model, not from the profile."""

    XML = """<mujoco><worldbody><body name="base_link" pos="1 2 0" euler="0 0 90">
      <geom type="box" size="0.1 0.1 0.1"/><body name="lidar_l_link" pos="0.1 0.2 0.3" euler="0 0 30"><geom size="0.01"/></body>
    </body></worldbody></mujoco>"""

    def test_a_body_mount_is_given_in_the_frame_of_the_base(self):
        from aiworker_robot.real.mujoco_base import body_mount  # noqa: PLC0415  (needs mujoco)
        model = mujoco.MjModel.from_xml_string(self.XML)
        data = mujoco.MjData(model)
        mujoco.mj_forward(model, data)
        mount = body_mount(model, data, 'lidar_l_link')
        self.assertAlmostEqual(mount['x'], 0.1, places=6)
        self.assertAlmostEqual(mount['y'], 0.2, places=6)
        self.assertAlmostEqual(mount['yaw_rad'], math.radians(30), places=6)
        self.assertAlmostEqual(mount['z'], 0.3, places=6)

    def test_a_body_the_model_lacks_is_none_so_the_profile_stands_in(self):
        from aiworker_robot.real.mujoco_base import body_mount  # noqa: PLC0415
        model = mujoco.MjModel.from_xml_string(self.XML)
        self.assertIsNone(body_mount(model, mujoco.MjData(model), 'lidar_r_link'))

    def test_the_sg2_model_has_no_lidar_bodies_and_the_link_says_where_the_mounts_came_from(self):
        from aiworker_robot.real.mujoco_link import MujocoLink  # noqa: PLC0415
        link = MujocoLink(PROFILE, WALL_SCENE)
        self.addCleanup(link.world.close)
        self.assertIn('the model has no body lidar_l_link, lidar_r_link', link._base.lidar_source)
        self.assertEqual(len(link._base.mounts), 2)


class Odometry(MujocoBaseTest):
    def test_without_noise_the_odometry_is_the_true_pose(self):
        self.drive(-0.2, 0.1, 0.3, 1.0)
        odom, truth = self.link.base_pose(), self.link.true_base_pose()
        self.assertAlmostEqual(odom.x, truth.x, places=9)
        self.assertAlmostEqual(odom.y, truth.y, places=9)
        self.assertAlmostEqual(odom.yaw, truth.yaw, places=9)


class NoisyOdometry(MujocoBaseTest):
    odom_noise = 0.1

    def test_with_noise_the_odometry_drifts_from_the_truth_a_little(self):
        self.drive(-0.2, 0.0, 0.0, 1.5)
        odom, truth = self.link.base_pose(), self.link.true_base_pose()
        self.assertGreater(abs(odom.x - truth.x), 1e-6)
        self.assertAlmostEqual(odom.x, truth.x, delta=0.3 * abs(truth.x))  # a few percent of the way, never a different place


if __name__ == '__main__':
    unittest.main()
