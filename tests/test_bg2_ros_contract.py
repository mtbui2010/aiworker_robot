"""Job AB: the BG2 sim publishes the real-like ROS topics, declared once in profile/ffw_bg2.yaml, and the dashboard reads the same ones.

Owner decision (2026-12-08): the old sim-only /aiworker/<cam>/image_raw Image topic is REPLACED. The BG2 has no measured topic list,
so its names are the SG2's measured ones (same ROBOTIS stack), every one `assumed` ("not measured on a BG2"). The BG2 sim has no base
and no lidar (profile base.type none), so there is no /odom, /scan or /tf; its cameras decide the image topics. Pure data: no ROS, no sim.
Needs robot_body with the `simros` package (branch ros-all); without it the contract-equals-connections class skips.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import json
import sys
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helper next to the tests, also under -m unittest
from body_needed import needs_body  # noqa: E402

from aiworker_robot import profile as facts  # noqa: E402
from aiworker_robot import site_connections

try:
    from robot_body.simros import expected_commands, expected_topics
    HAVE_SIMROS = True
except ImportError:  # a robot_body without the simros package
    HAVE_SIMROS = False

ROOT = Path(__file__).resolve().parents[1]
CAMERA_TOPICS = {  # profile camera -> the colour topic (the SG2's measured names; the overview is a sim-only view from outside)
    'head_cam': '/zed/zed_node/rgb/image_rect_color',
    'wrist_l_cam': '/camera_left/camera_left/color/image_rect_raw',
    'wrist_r_cam': '/camera_right/camera_right/color/image_rect_raw',
    'overview': '/sim_overview/color/image_rect_raw',
}
DEPTH_TOPICS = {  # the wrist RealSense cameras; the ZED head has no depth topic, and the overview is not a robot camera
    'wrist_l_cam': '/camera_left/camera_left/depth/image_rect_raw',
    'wrist_r_cam': '/camera_right/camera_right/depth/image_rect_raw',
}
CONTROLLERS = ['arm_l_controller', 'arm_r_controller', 'head_controller', 'lift_controller']
NOT_A_CONNECTION = {'/estop/state'}  # published for the agent; the dashboard has no tile for it


class ProfileDeclaresTheContract(unittest.TestCase):
    def setUp(self):
        self.body = facts.load_body('ffw_bg2')

    def fact(self, key):
        return self.body.contract[key]

    def test_the_topics_are_the_sg2s_names_and_all_assumed_for_a_bg2(self):
        for key, topic in (('joint_states_topic', '/joint_states'), ('estop_topic', '/estop/state')):
            self.assertEqual(self.fact(key).value, topic, key)
            self.assertEqual(self.fact(key).source, 'assumed', key)  # nothing is measured on a BG2
            self.assertIn('not measured on a BG2', self.fact(key).ref, key)

    def test_the_rates_are_the_owners_for_the_streams_a_bg2_has(self):
        for key, hz in (('joint_states_hz', 100), ('camera_hz', 10)):
            self.assertEqual(self.fact(key).value, hz, key)
            self.assertEqual(self.fact(key).source, 'assumed', key)

    def test_no_base_means_no_odom_scan_or_tf_topic(self):
        self.assertEqual(self.body.hardware_facts['base']['type'].value, 'none')
        for key in ('odom_topic', 'odom_hz', 'scan_topic', 'scan_hz', 'tf_topic'):
            self.assertNotIn(key, self.body.contract, key)

    def test_the_cameras_have_the_real_like_colour_topics_assumed_and_a_size(self):
        self.assertEqual({cam.name: cam.topic.value for cam in self.body.cameras}, CAMERA_TOPICS)
        for cam in self.body.cameras:
            self.assertEqual(cam.topic.source, 'assumed', cam.name)
            self.assertEqual(list(cam.size_wh.value), [640, 480], cam.name)
        overview = next(cam for cam in self.body.cameras if cam.name == 'overview')
        self.assertIn('sim only', overview.topic.ref)  # the real robot has no such camera

    def test_depth_is_the_wrist_cameras_only_and_the_ref_says_why(self):
        fact = self.fact('depth_topics')
        self.assertEqual((fact.value, fact.source), (DEPTH_TOPICS, 'assumed'))
        for camera in ('head_cam', 'overview'):
            self.assertNotIn(camera, fact.value)
        self.assertIn('not measured on a BG2', fact.ref)

    def test_the_four_controllers_own_the_19_joints_of_the_profile(self):
        fact = self.fact('controllers')
        self.assertEqual(sorted(fact.value), CONTROLLERS)
        self.assertEqual(sorted(name for joints in fact.value.values() for name in joints), sorted(self.body.names()))
        self.assertEqual((fact.source, 'not measured on a BG2' in fact.ref), ('assumed', True))

    def test_the_slot_gives_the_isolated_domain_41(self):
        self.assertEqual(self.body.ports['slot'].value, 1)


@unittest.skipUnless(HAVE_SIMROS, 'needs a robot_body with robot_body.simros (branch ros-all)')
class ContractEqualsConnections(unittest.TestCase):
    """The topics the BG2 sim publishes (profile) and the ones its dashboard site reads (site_connections.yaml) are the same."""

    def setUp(self):
        self.body = facts.load_body('ffw_bg2')
        self.published = expected_topics(self.body)  # {topic: message type}
        self.entries = site_connections.entries_for('bg2_sim')  # {connection: {topic, interface, ...}}
        self.connection_types = {entry['topic']: entry['interface'] for entry in self.entries.values()}

    def test_every_connection_is_published_with_the_same_message_type(self):
        for name, entry in self.entries.items():
            self.assertIn(entry['topic'], self.published, '%s is read by the dashboard but the sim does not publish it' % name)
            self.assertEqual(self.published[entry['topic']], entry['interface'], name)

    def test_the_connection_topics_are_the_contract_topics_exactly_but_the_estop(self):
        self.assertEqual(set(self.connection_types), set(self.published) - NOT_A_CONNECTION)
        self.assertEqual(set(self.published) - set(self.connection_types), NOT_A_CONNECTION)

    def test_the_bg2_site_lists_what_a_bg2_has_in_the_dashboard_order(self):
        self.assertEqual(list(self.entries), ['head_cam', 'wrist_l_cam', 'wrist_r_cam', 'wrist_l_depth', 'wrist_r_depth',
                                              'joint_states', 'overview'])  # no odom and no scan: a BG2 has no base

    def test_the_bg2_connections_are_the_sim_locations_without_the_base_streams(self):
        sim = site_connections.entries_for('sim')
        self.assertEqual(list(self.entries), [name for name in sim if name not in ('odom', 'scan', 'map')])
        for name, entry in self.entries.items():
            self.assertEqual(entry, sim[name], name)  # the one data file: nothing is written twice

    def test_the_sim_takes_the_joint_trajectory_topic_of_every_controller(self):
        self.assertEqual(expected_commands(self.body),
                         {'/%s/joint_trajectory' % name: 'trajectory_msgs/msg/JointTrajectory' for name in CONTROLLERS})


class TheLocationIsDeclaredWithItsReason(unittest.TestCase):
    def test_the_bg2_site_keeps_its_name_and_says_what_it_leaves_out_and_why(self):
        location = site_connections.location('bg2_sim')
        self.assertEqual((location['name'], location['robots'], location['leaves_out']), ('aiworker_sim', ['ffw_bg2'], ['odom', 'scan', 'map']))
        fact = yaml.safe_load(site_connections.DATA_FILE.read_text())['site_connections']['locations']['bg2_sim']
        self.assertEqual(fact['source'], 'assumed')
        self.assertIn('not measured on a BG2', fact['ref'])


class TheOldTopicIsGone(unittest.TestCase):
    """Owner: replace /aiworker/<cam>/image_raw entirely, no second copy kept."""

    def test_no_data_file_names_the_old_topic_or_its_section(self):
        for path in (ROOT / 'aiworker_robot' / 'configs' / 'site_connections.yaml', ROOT / 'profile' / 'ffw_bg2.yaml',
                     ROOT / 'profile' / 'ffw_sg2.yaml', ROOT / 'tests' / 'data' / 'sim_site_golden.json'):
            text = path.read_text(encoding='utf-8')
            self.assertNotIn('image_raw', text.replace('image_rect_raw', ''), path.name)
            self.assertNotIn('/aiworker/', text, path.name)
        self.assertNotIn('camera_topics', yaml.safe_load(site_connections.DATA_FILE.read_text()))

    def test_the_old_publisher_and_its_topic_module_are_removed(self):
        self.assertFalse((ROOT / 'sim' / 'scripts' / 'camera_publisher.py').exists())
        self.assertFalse((ROOT / 'aiworker_robot' / 'camera_topics.py').exists())

    def test_the_bg2_golden_site_has_the_new_connections_and_no_image_topic(self):
        golden = json.loads((ROOT / 'tests' / 'data' / 'sim_site_golden.json').read_text())
        names = [entry['name'] for entry in golden['ros_topic']['connections']]
        self.assertEqual(names, ['head_cam', 'wrist_l_cam', 'wrist_r_cam', 'wrist_l_depth', 'wrist_r_depth', 'joint_states', 'overview'])
        for entry in golden['ros_topic']['connections']:
            self.assertEqual(entry['type'], 'ros_topic', entry['name'])
            self.assertNotEqual(entry['config'].get('data_interface'), 'sensor_msgs/msg/Image', entry['name'])


class PosesAreDeclaredOnceInTheProfile(unittest.TestCase):
    def test_robot_yaml_has_no_poses_block_robot_body_fills_it_from_the_profile(self):
        self.assertNotIn('poses', yaml.safe_load((ROOT / 'robot.yaml').read_text()))
        self.assertIn('ready', yaml.safe_load((ROOT / 'profile' / 'ffw_bg2.yaml').read_text())['poses'])



@needs_body
class TheDeclarationGetsThePosesFromTheProfile(unittest.TestCase):
    def test_the_declaration_still_has_the_profiles_poses_when_robot_body_fills_them(self):
        from robot_body.unified.declaration import load_declaration
        profile_poses = yaml.safe_load((ROOT / 'profile' / 'ffw_bg2.yaml').read_text())['poses']
        self.assertEqual(load_declaration(ROOT / 'robot.yaml', 'ffw_bg2', 'mujoco').poses, profile_poses)

    def test_the_sg2_variant_gets_the_sg2_poses_not_the_bg2_ones(self):
        from robot_body.unified.declaration import load_declaration
        poses = load_declaration(ROOT / 'robot.yaml', 'ffw_sg2', None).poses
        self.assertEqual(poses, yaml.safe_load((ROOT / 'profile' / 'ffw_sg2.yaml').read_text())['poses'])

    def test_the_mujoco_driver_refuses_a_declaration_without_a_ready_pose_instead_of_starting_at_home(self):
        try:
            from aiworker_robot.mujoco_driver import AiworkerMujocoDriver
            from robot_body.unified.driver import DriverError
        except ImportError:  # the system python has no mujoco
            self.skipTest('needs the sim python (mujoco)')
        from types import SimpleNamespace
        with self.assertRaises(DriverError) as raised:
            AiworkerMujocoDriver(SimpleNamespace(poses={}), scene='workbench_pick_place')
        self.assertIn('ready', str(raised.exception))


if __name__ == '__main__':
    unittest.main()
