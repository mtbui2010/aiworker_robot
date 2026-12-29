"""Job NV1, the files around the navigation run: Nav2's parameters, the launch file, the script, the apt lists, the obstacle scene, the docs.

No ROS, no container: the yaml, the launch file and the script are read as text. The runs themselves were done in the container
(docs/slam_navigation.md "Navigation in the sim").
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import ast
import re
import subprocess
import unittest
from pathlib import Path

import yaml

from aiworker_robot import slam_map
from aiworker_robot.nav import cmd_bridge, goal
from aiworker_robot.real.base import BaseConfig

ROOT = Path(__file__).resolve().parents[1]
PARAMS = ROOT / 'sim' / 'config' / 'nav' / 'navigation_mppi.yaml'
LAUNCH = ROOT / 'sim' / 'config' / 'nav' / 'navigation_launch.py'
SCRIPT = ROOT / 'sim' / 'scripts' / 'run_nav.sh'
APT = ROOT / 'sim' / 'docker' / 'ros'
BOX_SCENE = ROOT / 'sim' / 'scenes' / 'sg2' / 'mapping_room_box.xml'
SAVED_MAP = ROOT / 'sim' / 'maps' / 'mapping_room.yaml'
DOC = ROOT / 'docs' / 'slam_navigation.md'
CAPS = BaseConfig()  # the base service's own caps

try:
    import mujoco
except ImportError:  # the sym environment has no MuJoCo
    mujoco = None


def code_of(path):
    """The file without its comment lines."""
    return '\n'.join(line for line in path.read_text().splitlines() if not line.lstrip().startswith('#'))


class Parameters(unittest.TestCase):
    def setUp(self):
        self.values = yaml.safe_load(PARAMS.read_text())
        self.controller = self.values['controller_server']['ros__parameters']['FollowPath']

    def test_nav2_never_asks_for_more_than_the_base_service_allows(self):
        for key in ('vx_max', 'vy_max'):
            self.assertLessEqual(self.controller[key], CAPS.max_linear_m_s, key)
        self.assertLessEqual(self.controller['wz_max'], CAPS.max_angular_rad_s)
        for key in ('vx_min', 'vy_min'):
            self.assertGreaterEqual(self.controller[key], -CAPS.max_linear_m_s, key)
        behaviors = self.values['behavior_server']['ros__parameters']
        self.assertLessEqual(behaviors['max_rotational_vel'], CAPS.max_angular_rad_s)  # a spin recovery is a command too

    def test_the_rest_is_ROBOTIS_navigation_mppi(self):  # R1 report, section 2; ROBOTIS-GIT/ai_worker ffw_navigation/config/navigation_mppi.yaml
        self.assertEqual(self.controller['motion_model'], 'Omni')
        self.assertEqual(self.controller['plugin'], 'nav2_mppi_controller::MPPIController')
        self.assertEqual((self.controller['time_steps'], self.controller['model_dt'], self.controller['batch_size']), (40, 0.05, 1200))
        self.assertEqual(self.values['amcl']['ros__parameters']['robot_model_type'], 'nav2_amcl::OmniMotionModel')
        self.assertEqual(self.values['planner_server']['ros__parameters']['GridBased']['plugin'], 'nav2_smac_planner::SmacPlannerHybrid')
        for name in ('local_costmap', 'global_costmap'):
            self.assertEqual(self.values[name][name]['ros__parameters']['robot_radius'], 0.44)
        self.assertEqual(self.values['controller_server']['ros__parameters']['controller_frequency'], 20.0)

    def test_the_header_names_the_source_and_every_change(self):
        header = '\n'.join(PARAMS.read_text().splitlines()[:25])
        self.assertIn('ROBOTIS-GIT/ai_worker', header)
        for word in ('speeds', 'xy_goal_tolerance', 'progress_checker', 'temperature', 'FollowPath', 'GridBased'):
            self.assertIn(word, header)

    def test_the_start_pose_is_the_sim_robots_start(self):
        pose = self.values['amcl']['ros__parameters']
        self.assertTrue(pose['set_initial_pose'])
        self.assertEqual((pose['initial_pose']['x'], pose['initial_pose']['y'], pose['initial_pose']['yaw']), (0.0, 0.0, 0.0))

    def test_the_goal_is_reached_within_the_jobs_tolerance(self):
        checker = self.values['controller_server']['ros__parameters']['general_goal_checker']
        self.assertLessEqual(checker['xy_goal_tolerance'], goal.XY_TOLERANCE_M)
        self.assertLessEqual(checker['yaw_goal_tolerance'], goal.YAW_TOLERANCE_RAD)

    def test_the_sim_clock_is_not_in_the_file(self):
        self.assertNotIn('use_sim_time', PARAMS.read_text().replace('No use_sim_time anywhere', ''))


class LaunchFile(unittest.TestCase):
    def setUp(self):
        self.text = code_of(LAUNCH)

    def test_the_controller_and_the_behaviors_write_nav_cmd_vel_never_cmd_vel(self):
        self.assertIn("OUTPUT_TOPIC = 'nav_cmd_vel'", self.text)
        self.assertEqual(self.text.count("remappings=remap"), 2)  # controller_server and behavior_server
        self.assertIn("remap = [('cmd_vel', OUTPUT_TOPIC)]", self.text)

    def test_the_two_nodes_that_publish_velocity_are_exactly_the_remapped_ones(self):
        for executable in ('controller_server', 'behavior_server'):
            block = re.search(r"executable='%s'.*?\)," % executable, self.text, re.S).group(0)
            self.assertIn('remappings=remap', block, executable)
        for executable in ('map_server', 'amcl', 'planner_server', 'smoother_server', 'bt_navigator'):
            self.assertNotIn('remappings', re.search(r"executable='%s'.*?\)," % executable, self.text, re.S).group(0))

    def test_use_sim_time_is_false_for_every_node(self):
        self.assertIn("common = {'use_sim_time': False}", self.text)
        nodes = [call for call in ast.walk(ast.parse(LAUNCH.read_text())) if isinstance(call, ast.Call) and getattr(call.func, 'id', '') == 'Node']
        self.assertEqual(len(nodes), 9)
        for call in nodes:  # every node's parameter list carries `common` (use_sim_time False)
            parameters = next(keyword.value for keyword in call.keywords if keyword.arg == 'parameters')
            self.assertIn('common', [item.id for item in parameters.elts if isinstance(item, ast.Name)])

    def test_it_never_publishes_anything_itself(self):
        self.assertNotIn('create_publisher', self.text)
        self.assertNotIn("'/cmd_vel'", self.text)

    def test_it_starts_the_localization_and_the_navigation_nodes_of_the_job(self):
        for executable in ('map_server', 'amcl', 'controller_server', 'planner_server', 'behavior_server', 'bt_navigator'):
            self.assertIn("executable='%s'" % executable, self.text)

    def test_a_bad_initial_pose_is_refused_not_guessed(self):
        namespace = {}
        exec(_initial_pose_source(), namespace)  # noqa: S102  (our own file's one pure function: importing the file needs ROS' launch packages)
        self.assertEqual(namespace['_initial_pose']('1 -2 0.5'), {'initial_pose.x': 1.0, 'initial_pose.y': -2.0, 'initial_pose.yaw': 0.5})
        self.assertEqual(namespace['_initial_pose'](''), {})
        with self.assertRaises(ValueError):
            namespace['_initial_pose']('1 2')


def _initial_pose_source():
    """The text of `_initial_pose` of the launch file alone (importing the file needs ROS' launch packages)."""
    text = LAUNCH.read_text()
    start = text.index('def _initial_pose')
    return text[start:text.index('def _nodes')]


class Bridge(unittest.TestCase):
    def test_it_listens_on_the_topic_the_launch_file_writes(self):
        self.assertIn("default='/nav_cmd_vel'", Path(cmd_bridge.__file__).read_text())

    def test_it_publishes_nothing(self):
        for module in (cmd_bridge, goal):
            self.assertNotIn('create_publisher', Path(module.__file__).read_text(), module.__name__)

    def test_its_clip_uses_the_services_own_function(self):
        self.assertEqual(cmd_bridge.clip_velocity.__module__, 'aiworker_robot.real.base')


class Script(unittest.TestCase):
    def setUp(self):
        self.text = SCRIPT.read_text()
        self.code = code_of(SCRIPT)

    def test_it_is_valid_bash(self):
        done = subprocess.run(['bash', '-n', str(SCRIPT)], capture_output=True, text=True, check=False)
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_it_has_its_verbs(self):
        for verb in ('start)', 'stop)', 'status)', 'goal)', 'check)'):
            self.assertIn(verb, self.text)

    def test_it_isolates_the_ros_environment_before_any_ros_command(self):
        first_ros = min(self.text.index(word) for word in ('ros2 pkg', 'ros2 launch', 'ros2 topic'))
        self.assertLess(self.text.index('aiworker_robot.slam_env'), first_ros)
        self.assertIn('eval "$lines"', self.text)
        self.assertRegex(self.text, r'ROS_DOMAIN_ID.*!= 30')
        self.assertIn('ZENOH_|RMW_ZENOH', self.text)

    def test_it_refuses_the_real_robots_service_ports_and_other_hosts(self):
        self.assertRegex(self.text, r'21020\|22020')
        self.assertIn('is not a loopback address', self.text)
        for word in ('192.168.6', '7447'):
            self.assertNotIn(word, self.code, word)

    def test_it_never_publishes_a_velocity(self):
        self.assertNotRegex(self.code, r'ros2 topic pub|-r\s+cmd_vel|cmd_vel:=')

    def test_it_checks_the_one_writer_rule(self):
        self.assertIn('publishers_of /cmd_vel', self.code)
        self.assertIn('the base service must be the only writer', self.code)
        self.assertIn('one writer', self.text)

    def test_it_starts_the_launch_file_and_the_bridge_with_use_sim_time_false_inside(self):
        self.assertIn('navigation_launch.py', self.code)
        self.assertIn('aiworker_robot.nav.cmd_bridge', self.code)
        self.assertIn('use_sim_time false', self.text)

    def test_it_stops_the_bridge_before_nav2(self):
        stop = self.code[self.code.index('stop() {'):]
        self.assertLess(stop.index('stop_group "$BRIDGE_PID"'), stop.index('stop_nav'))


class AptLists(unittest.TestCase):
    NODES = ('amcl', 'planner', 'controller', 'bt-navigator', 'behaviors', 'lifecycle-manager', 'mppi-controller', 'smac-planner',
             'costmap-2d', 'smoother', 'navfn-planner', 'msgs')

    def test_both_releases_list_the_nav2_nodes_the_script_starts(self):
        for release in ('jazzy', 'humble'):
            lines = [line.strip() for line in (APT / (release + '.apt')).read_text().splitlines()]
            for node in self.NODES:
                self.assertIn('ros-%s-nav2-%s' % (release, node), lines, '%s.apt' % release)

    def test_the_big_bringup_package_is_not_listed(self):
        for release in ('jazzy', 'humble'):
            lines = [line.strip() for line in (APT / (release + '.apt')).read_text().splitlines()]
            self.assertNotIn('ros-%s-nav2-bringup' % release, lines)  # it pulls hundreds of packages (simulators) the sim does not use


class ObstacleScene(unittest.TestCase):
    def setUp(self):
        self.text = BOX_SCENE.read_text()

    def test_it_is_the_mapping_room_plus_one_box(self):
        self.assertIn('<include file="mapping_room.xml"/>', self.text)
        self.assertEqual(len(re.findall(r'<geom ', re.sub(r'<!--.*?-->', '', self.text, flags=re.S))), 1)

    def test_the_box_is_on_the_way_to_the_goal_of_the_runs_and_the_saved_map_does_not_know_it(self):
        position = [float(value) for value in re.search(r'name="obstacle_box".*?pos="([^"]+)"', self.text).group(1).split()]
        grid = slam_map.read_map(SAVED_MAP)
        column = int((position[0] - grid.origin[0]) / grid.resolution)
        row = grid.height - 1 - int((position[1] - grid.origin[1]) / grid.resolution)
        self.assertEqual(grid.state(column, row), 'free')  # the saved map was made without the box
        self.assertTrue(1.0 < position[0] < 2.3 and -1.3 < position[1] < -0.9)  # on the south corridor, between the start and (2.6, -1.1)

    @unittest.skipIf(mujoco is None, 'needs MuJoCo (the sim environment)')
    def test_it_compiles_and_holds_every_solid_of_the_room_and_the_box(self):
        model = mujoco.MjModel.from_xml_path(str(BOX_SCENE))
        names = {model.geom(index).name for index in range(model.ngeom)}
        self.assertTrue({'wall_north', 'wall_south', 'wall_west', 'wall_east', 'block_centre', 'block_corner', 'block_shelf',
                         'obstacle_box'} <= names)


class Docs(unittest.TestCase):
    def test_the_navigation_section_is_there_with_the_commands(self):
        text = DOC.read_text()
        self.assertIn('## Navigation in the sim', text)
        for word in ('run_nav.sh start', 'cmd_bridge', 'nav_cmd_vel', 'one writer'):
            self.assertIn(word, text)


if __name__ == '__main__':
    unittest.main()
