"""Job SL1, the files around the SLAM run: ROBOTIS's parameters, the script, the apt lists, the sim-only /map connection, its decoder.

No ROS, no MuJoCo, no container: the script and the yaml are read as text. The run itself was done in the container (docs/slam_navigation.md).
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import re
import subprocess
import unittest
from pathlib import Path
from types import SimpleNamespace

import yaml

from aiworker_robot import map_codecs, site_connections

ROOT = Path(__file__).resolve().parents[1]
PARAMS = ROOT / 'sim' / 'config' / 'slam' / 'mapper_params_online_sync.yaml'
SCRIPT = ROOT / 'sim' / 'scripts' / 'run_slam.sh'
APT = ROOT / 'sim' / 'docker' / 'ros'
ROOM = ROOT / 'sim' / 'scenes' / 'sg2' / 'mapping_room.xml'

try:
    from robot_body.simros import isolation  # noqa: F401
    HAVE_SIMROS = True
except ImportError:  # a robot_body without the simros package
    HAVE_SIMROS = False


class RobotisParameters(unittest.TestCase):
    def setUp(self):
        self.values = yaml.safe_load(PARAMS.read_text())['slam_toolbox']['ros__parameters']

    def test_the_values_are_ROBOTIS_sync_mapper_values(self):  # R1 report, section 2
        expected = {'odom_frame': 'odom', 'map_frame': 'map', 'base_frame': 'base_link', 'scan_topic': '/scan', 'mode': 'mapping',
                    'resolution': 0.05, 'max_laser_range': 20.0, 'minimum_time_interval': 0.5, 'transform_timeout': 0.2,
                    'tf_buffer_duration': 30.0, 'minimum_travel_distance': 0.5, 'minimum_travel_heading': 0.5,
                    'map_update_interval': 5.0, 'do_loop_closing': True, 'restamp_tf': False,
                    'solver_plugin': 'solver_plugins::CeresSolver'}
        for key, value in expected.items():
            self.assertEqual(self.values[key], value, key)

    def test_the_sim_clock_is_not_in_the_file_it_is_passed_false_by_the_script(self):
        self.assertNotIn('use_sim_time', self.values)  # the launch file's default is true: the script must override it
        self.assertRegex(SCRIPT.read_text(), r'use_sim_time:=false')

    def test_the_header_names_the_source(self):
        self.assertIn('ROBOTIS-GIT/ai_worker', PARAMS.read_text().splitlines()[1])


class Script(unittest.TestCase):
    def setUp(self):
        self.text = SCRIPT.read_text()

    def test_it_is_valid_bash(self):
        done = subprocess.run(['bash', '-n', str(SCRIPT)], capture_output=True, text=True, check=False)
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_it_has_the_four_verbs(self):
        for verb in ('start)', 'stop)', 'status)', 'save)', 'check)'):
            self.assertIn(verb, self.text)

    def test_it_isolates_the_ros_environment_before_any_ros_command(self):
        first_ros = min(self.text.index(word) for word in ('ros2 pkg', 'ros2 launch', 'ros2 run'))
        self.assertLess(self.text.index('aiworker_robot.slam_env'), first_ros)
        self.assertIn('eval "$lines"', self.text)
        self.assertRegex(self.text, r'ROS_DOMAIN_ID.*!= 30')  # the real robot's domain is refused again in bash
        self.assertIn('ZENOH_|RMW_ZENOH', self.text)

    def test_it_never_publishes_a_velocity(self):
        code = '\n'.join(line for line in self.text.splitlines() if not line.lstrip().startswith('#'))
        self.assertNotRegex(code, r'ros2 topic pub|cmd_vel:=|-r\s+cmd_vel')
        self.assertIn('publishes no cmd_vel', self.text)  # status says whether the one-writer rule holds

    def test_it_never_names_the_real_robot(self):
        code = '\n'.join(line for line in self.text.splitlines() if not line.lstrip().startswith('#'))
        for word in ('192.168.6', '21020', '22020', '7447'):  # the robot's address, its API and motion ports, its Zenoh router
            self.assertNotIn(word, code, word)

    def test_it_launches_the_sync_slam_with_ROBOTIS_parameters(self):
        self.assertIn('online_sync_launch.py', self.text)
        self.assertIn('slam_params_file:="$PARAMS"', self.text)
        self.assertIn('mapper_params_online_sync.yaml', self.text)

    def test_the_default_domain_distro_is_jazzy_where_slam_toolbox_was_installed(self):
        self.assertIn('ROS_DISTRO=${ROS_DISTRO:-jazzy}', self.text)


class AptLists(unittest.TestCase):
    def test_both_releases_list_slam_toolbox_and_the_map_saver(self):
        for release in ('jazzy', 'humble'):
            lines = [line.strip() for line in (APT / (release + '.apt')).read_text().splitlines()]
            for package in ('slam-toolbox', 'nav2-map-server'):
                self.assertIn('ros-%s-%s' % (release, package), lines, '%s.apt' % release)


class MapConnection(unittest.TestCase):
    def test_the_sim_site_has_the_map_and_the_real_site_does_not(self):
        sim, real = site_connections.entries_for('sim'), site_connections.entries_for('real')
        self.assertEqual(sim['map']['topic'], '/map')
        self.assertEqual(sim['map']['interface'], 'nav_msgs/msg/OccupancyGrid')
        self.assertEqual(sim['map']['backend'], 'ros_topic')
        self.assertNotIn('map', real)  # the real list is unchanged until SLAM runs on the robot

    def test_it_is_read_only_like_every_connection(self):
        entry = site_connections.sim_only_entries()['map']
        self.assertNotIn('cmd', entry['topic'])
        self.assertNotIn('camera', entry)

    def test_the_decoder_named_is_the_one_of_this_repo(self):
        self.assertEqual(site_connections.sim_only_entries()['map']['decode'], 'aiworker_robot.map_codecs:decode_occupancy_grid')


class DecodeOccupancyGrid(unittest.TestCase):
    def message(self, width=3, height=2, data=(-1, 0, 100, 0, 0, 100)):
        origin = SimpleNamespace(position=SimpleNamespace(x=-1.5, y=-2.0), orientation=SimpleNamespace(x=0.0, y=0.0, z=0.0, w=1.0))
        info = SimpleNamespace(resolution=0.05, width=width, height=height, origin=origin)
        return SimpleNamespace(info=info, data=list(data))

    def test_the_cells_keep_their_order_and_their_minus_one(self):
        decoded = map_codecs.decode_occupancy_grid(self.message())
        self.assertEqual(decoded['grid'].shape, (2, 3))
        self.assertEqual(decoded['grid'].tolist(), [[-1, 0, 100], [0, 0, 100]])  # row 0 = the bottom of the map, as in the message

    def test_the_info_is_what_the_agents_snapshot_reads(self):
        info = map_codecs.decode_occupancy_grid(self.message())['info']
        self.assertEqual((info['resolution'], info['width'], info['height']), (0.05, 3, 2))
        self.assertEqual(info['origin'], {'position': {'x': -1.5, 'y': -2.0}, 'orientation': {'z': 0.0, 'w': 1.0}})

    def test_a_size_that_does_not_match_the_data_is_an_error_not_a_guess(self):
        with self.assertRaises(ValueError):
            map_codecs.decode_occupancy_grid(self.message(width=4))


@unittest.skipUnless(HAVE_SIMROS, 'needs a robot_body with robot_body.simros (branch ros-sim)')
class IsolatedEnvironment(unittest.TestCase):
    """aiworker_robot.slam_env: the SLAM run gets the sim's own domain or nothing."""

    def lines(self, env):
        from aiworker_robot import slam_env  # noqa: PLC0415
        return slam_env.shell_lines('ffw_sg2', env)

    def test_it_exports_the_sim_domain_loopback_and_removes_every_zenoh_variable(self):
        env = {'ROS_DOMAIN_ID': '30', 'RMW_IMPLEMENTATION': 'rmw_zenoh_cpp', 'ZENOH_ROUTER_CHECK_ATTEMPTS': '5',
               'RMW_ZENOH_CONFIG': 'x', 'ZENOH_CONFIG_OVERRIDE': 'connect/endpoints=["tcp/192.168.6.2:7447"]', 'PATH': '/usr/bin'}
        lines = self.lines(env)
        self.assertIn('export ROS_DOMAIN_ID=41', lines)
        self.assertIn('export ROS_LOCALHOST_ONLY=1', lines)
        self.assertIn('unset RMW_IMPLEMENTATION', lines)  # the Zenoh RMW goes back to the default
        for name in ('ZENOH_ROUTER_CHECK_ATTEMPTS', 'RMW_ZENOH_CONFIG', 'ZENOH_CONFIG_OVERRIDE'):
            self.assertIn('unset %s' % name, lines)
        self.assertFalse(any('192.168.6.2' in line for line in lines))

    def test_the_real_robots_domain_never_comes_out(self):
        for env in ({}, {'ROS_DOMAIN_ID': '30'}, {'ROS_DOMAIN_ID': '41'}):
            lines = self.lines(env)
            self.assertFalse(any(re.fullmatch(r'export ROS_DOMAIN_ID=30', line) for line in lines), lines)

    def test_a_profile_without_a_slot_is_refused_with_a_reason(self):
        from aiworker_robot import slam_env  # noqa: PLC0415
        self.assertEqual(slam_env.main(['no_such_profile']), 1)


class MappingRoomScene(unittest.TestCase):
    def test_the_scene_is_next_to_the_workbench_one_not_in_the_bg2_list(self):
        self.assertTrue(ROOM.is_file())
        self.assertEqual(ROOM.parent.name, 'sg2')  # sim/scenes/*.xml is the BG2's list (checked against its declaration)

    def test_it_includes_the_sg2_model_and_has_no_mocap_or_joint_of_its_own(self):
        text = ROOM.read_text()
        self.assertIn('ffw_sg2.xml', text)
        self.assertNotIn('<freejoint', text)  # nothing in the room can be pushed: the map must hold still


if __name__ == '__main__':
    unittest.main()
