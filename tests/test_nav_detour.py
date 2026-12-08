"""Job NV2, why Nav2 did not drive round the box and why it stood at the mouth of the north corridor (the two NV1 failures).

No ROS, no container: the yaml and the scene files are read as text; the runs themselves are in docs/slam_navigation.md
("Navigation in the sim", NV2). Each test below goes red when the changed yaml value goes back to the NV1 / ROBOTIS value.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import math
import unittest
from pathlib import Path

import yaml

from aiworker_robot import slam_map
from aiworker_robot.nav import cmd_bridge, nav_check
from aiworker_robot.real.base import BaseConfig

ROOT = Path(__file__).resolve().parents[1]
PARAMS = ROOT / 'sim' / 'config' / 'nav' / 'navigation_mppi.yaml'
SCRIPT = ROOT / 'sim' / 'scripts' / 'run_nav.sh'
ROOM = ROOT / 'sim' / 'scenes' / 'sg2' / 'mapping_room.xml'
BOX_SCENE = ROOT / 'sim' / 'scenes' / 'sg2' / 'mapping_room_box.xml'
DOC = ROOT / 'docs' / 'slam_navigation.md'
CHANGELOG = ROOT / 'CHANGELOG.md'
CAPS = BaseConfig()  # the base service's own caps
ROBOTIS_COST_WEIGHT = 4.0  # CostCritic cost_weight of ROBOTIS's navigation_mppi.yaml (read 2026-12-08)
ROBOTIS_SPEED_M_S = 0.55  # the vx_max that weight was fitted for (same file)
INSCRIBED_COST = 253  # costmap value of a cell the robot's circle cannot enter


def params():
    return yaml.safe_load(PARAMS.read_text())


def boxes_by_name():
    """The room's boxes and the obstacle box, by name."""
    return {box.name: box for scene in (ROOM, BOX_SCENE) for box in slam_map.scene_boxes(scene)}


def free_width(low_box, high_box):
    """The free distance (m) along y between the upper face of `low_box` and the lower face of `high_box`."""
    return (high_box.cy - high_box.hy) - (low_box.cy + low_box.hy)


class Costmaps(unittest.TestCase):
    def test_the_global_costmap_marks_what_the_scan_sees(self):  # without it the planner drives straight through a box the map does not know
        values = params()
        layer = values['global_costmap']['global_costmap']['ros__parameters']['obstacle_layer']['scan']
        self.assertTrue(layer['marking'])
        self.assertTrue(layer['clearing'])

    def test_the_local_costmap_marks_too(self):  # it is what stops MPPI in front of an obstacle
        layer = params()['local_costmap']['local_costmap']['ros__parameters']['obstacle_layer']['scan']
        self.assertTrue(layer['marking'])

    def test_both_costmaps_use_the_same_robot_radius_and_scan(self):
        costmaps = [params()[name][name]['ros__parameters'] for name in ('global_costmap', 'local_costmap')]
        self.assertEqual({c['robot_radius'] for c in costmaps}, {0.44})
        self.assertEqual({c['obstacle_layer']['scan']['topic'] for c in costmaps}, {'/scan'})


class CostCritic(unittest.TestCase):
    def test_its_weight_shrinks_with_the_speed_cap_like_the_temperature_did(self):
        weight = params()['controller_server']['ros__parameters']['FollowPath']['CostCritic']['cost_weight']
        self.assertGreater(weight, 0.0)
        self.assertLessEqual(weight, ROBOTIS_COST_WEIGHT * CAPS.max_linear_m_s / ROBOTIS_SPEED_M_S + 1e-9)  # 4.0 x 0.1 / 0.55

    def test_a_lethal_or_inscribed_cell_still_costs_the_collision_cost(self):
        critic = params()['controller_server']['ros__parameters']['FollowPath']['CostCritic']
        self.assertGreaterEqual(critic['collision_cost'], 1.0e6)
        self.assertFalse(critic['consider_footprint'])  # the circle of the costmap is the footprint


class LateTransforms(unittest.TestCase):
    """On the shared host AMCL's map -> odom was 0.4 to 1.8 s late in some NV2 runs (a scan gap of 0.6 s was seen): the controller aborted at once."""

    def test_amcl_stamps_map_to_odom_three_seconds_ahead_so_that_a_late_scan_does_not_leave_it_expired(self):
        self.assertGreaterEqual(params()['amcl']['ros__parameters']['transform_tolerance'], 3.0)  # ROBOTIS: 1.0

    def test_the_bridge_idles_without_commands_so_a_waiting_controller_leaves_the_base_standing(self):
        self.assertLessEqual(cmd_bridge.COMMAND_TIMEOUT_S, 0.5)  # no command for this long = no move step

    def test_a_lifecycle_query_of_the_script_cannot_hang_it(self):  # `ros2 lifecycle get` waited 8 minutes for a lost reply
        script = SCRIPT.read_text()
        self.assertRegex(script, r'lifecycle_state\(\) \{ timeout \d+ ros2 lifecycle get')


class StopTiming(unittest.TestCase):
    """NV1 read the base every 0.5 s, so "stood still within 0.3 s" could only be claimed by luck: a Stop run reads it every 0.1 s."""

    def test_a_stop_run_reads_the_base_at_least_every_tenth_of_a_second(self):
        self.assertLessEqual(nav_check.sample_period('stop'), 0.1)

    def test_the_other_runs_keep_the_half_second_of_nv1(self):
        for kind in ('reach', 'obstacle'):
            self.assertEqual(nav_check.sample_period(kind), 0.5)

    def test_the_period_can_be_asked_for_but_not_zero(self):
        self.assertEqual(nav_check.sample_period('reach', 0.2), 0.2)
        for bad in (0.0, -1.0):
            with self.assertRaises(ValueError):
                nav_check.sample_period('stop', bad)


class Corridors(unittest.TestCase):
    """The scene's numbers: the box closes the south corridor, the north one is passable for the 0.88 m circle (so the wide-corridor scene is not needed)."""

    def setUp(self):
        self.boxes = boxes_by_name()
        self.radius = params()['global_costmap']['global_costmap']['ros__parameters']['robot_radius']

    def test_the_north_corridor_is_wider_than_the_robots_diameter(self):
        width = free_width(self.boxes['block_centre'], self.boxes['block_shelf'])
        self.assertAlmostEqual(width, 1.4, places=6)
        self.assertGreater(width, 2 * self.radius)

    def test_the_inflated_centre_of_the_north_corridor_is_not_an_occupied_cell(self):
        inflation = params()['global_costmap']['global_costmap']['ros__parameters']['inflation_layer']
        centre = free_width(self.boxes['block_centre'], self.boxes['block_shelf']) / 2.0
        cost = (INSCRIBED_COST - 1) * math.exp(-inflation['cost_scaling_factor'] * (centre - self.radius))
        self.assertLess(cost, INSCRIBED_COST - 1)
        self.assertGreater(cost, 50)  # not free either: the controller really has to accept a costly cell (the NV1 failure)

    def test_the_box_leaves_no_room_for_the_robot_in_the_south_corridor(self):
        box, wall, block = self.boxes['obstacle_box'], self.boxes['wall_south'], self.boxes['block_centre']
        self.assertLess(free_width(wall, box), 2 * self.radius)  # between the box and the south wall
        self.assertLess(free_width(box, block), 2 * self.radius)  # between the box and the centre block

    def test_the_obstacle_scene_is_unchanged_by_this_job(self):
        self.assertEqual((self.boxes['obstacle_box'].cx, self.boxes['obstacle_box'].cy), (1.4, -1.1))


class Documentation(unittest.TestCase):
    def test_the_header_of_the_yaml_gives_each_nv2_change_and_its_reason(self):
        header = '\n'.join(line for line in PARAMS.read_text().splitlines() if line.startswith('#'))
        for word in ('NV2', 'CostCritic', 'cost_weight', 'obstacle_layer', 'marking'):
            self.assertIn(word, header)

    def test_the_doc_and_the_changelog_name_the_cause_and_the_runs(self):
        for path in (DOC, CHANGELOG):
            text = path.read_text()
            self.assertIn('NV2', text, path.name)
            self.assertIn('marking', text, path.name)
            self.assertIn('cost_weight', text, path.name)


if __name__ == '__main__':
    unittest.main()
