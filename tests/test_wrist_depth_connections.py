"""The wrist depth connections (wrist_l_depth, wrist_r_depth) of configs/site_connections.yaml (job DE1).

Owner decisions (2026-12-08): only the wrist depth (the head ZED publishes no depth topic); rgb AND depth go to the dashboard as
CompressedImage on the `.../compressed` topics (not compressedDepth); the sim publishes the same names, so the real site and the
SG2 sim site have the same list (only the location name and the sim-only overview differ). Pure data: no ROS, no robot.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import json
import tempfile
import unittest

import yaml

from aiworker_robot import real_topics, site, site_connections

REAL = {'AIWORKER_REAL_ROBOT': '1'}
SG2_SIM = {'ROBOT': 'ffw_sg2'}
DEPTH_TOPICS = {  # connection name -> the topic of the robot (topic list read on 2026-12-08)
    'wrist_l_depth': '/camera_left/camera_left/depth/image_rect_raw/compressed',
    'wrist_r_depth': '/camera_right/camera_right/depth/image_rect_raw/compressed',
}
COMPRESSED = 'sensor_msgs/msg/CompressedImage'


def written(env, kind='ros_topic'):
    """The connections.json list that write_site writes for `env`."""
    with tempfile.TemporaryDirectory() as tmp:
        config_dir = site.write_site(tmp, kind=kind, env=env)
        return site.read_connections(config_dir, site.site_name(env))


class DepthEntriesTest(unittest.TestCase):
    def setUp(self):
        self.raw = yaml.safe_load(site_connections.DATA_FILE.read_text())['site_connections']['connections']

    def test_both_wrist_depth_connections_are_in_the_common_part_with_the_robots_topics(self):
        for name, topic in DEPTH_TOPICS.items():
            value = self.raw[name]['value']
            self.assertEqual((value['topic'], value['interface']), (topic, COMPRESSED), name)
            self.assertTrue(value['camera'], name)  # a tile of the dashboard (is_camera)

    def test_the_depth_is_the_plain_compressed_transport_not_compressedDepth(self):
        for name in DEPTH_TOPICS:
            self.assertTrue(self.raw[name]['value']['topic'].endswith('/image_rect_raw/compressed'), name)
            self.assertNotIn('compressedDepth', json.dumps(self.raw[name]))

    def test_each_depth_entry_says_where_it_comes_from(self):
        for name in DEPTH_TOPICS:
            self.assertEqual(self.raw[name]['source'], 'sourced', name)
            self.assertIn('2026-12-08', self.raw[name]['ref'], name)
            self.assertEqual(self.raw[name]['backend'], 'ros_topic', name)

    def test_the_head_has_no_depth_connection_because_the_zed_publishes_none(self):
        self.assertEqual(sorted(name for name in self.raw if name.endswith('_depth')), sorted(DEPTH_TOPICS))

    def test_no_camera_info_connection_because_the_dashboard_does_not_need_one(self):
        for name, fact in self.raw.items():
            self.assertNotIn('CameraInfo', fact['value']['interface'], name)
            self.assertNotIn('camera_info', fact['value']['topic'], name)

    def test_the_depth_tiles_follow_the_colour_tiles_in_the_dashboard_order(self):
        names = list(self.raw)
        self.assertEqual(names[:5], ['head_cam', 'wrist_l_cam', 'wrist_r_cam', 'wrist_l_depth', 'wrist_r_depth'])

    def test_real_topics_keeps_its_cameras_and_lists_the_depth_tiles_apart(self):
        data = real_topics.load()
        self.assertEqual(list(data['cameras']), ['head_cam', 'wrist_l_cam', 'wrist_r_cam'])
        self.assertEqual({name: spec['topic'] for name, spec in data['depth'].items()}, DEPTH_TOPICS)
        self.assertEqual(list(data['state']), ['joint_states', 'odom', 'scan'])  # no depth tile among the state topics


class SameListTest(unittest.TestCase):
    def setUp(self):
        self.real = [entry for entry in written(REAL) if entry['config']['is_client']]  # vla_bin's publishers are real only
        self.sim = written(SG2_SIM)

    def test_the_real_site_and_the_sim_site_both_have_the_depth_tiles_as_cameras(self):
        for label, connections in (('real', self.real), ('sim', self.sim)):
            by_name = {entry['name']: entry['config'] for entry in connections}
            for name, topic in DEPTH_TOPICS.items():
                config = by_name[name]
                self.assertEqual((config['conn_name'], config['data_interface']), (topic, COMPRESSED), label + name)
                self.assertTrue(config['is_camera'], label + name)
                self.assertEqual(config['decode_func'], site.DECODE_DEPTH, label + name)

    def test_the_sim_list_is_the_real_list_plus_the_overview_entry_by_entry(self):
        # the sim-only entries: the overview camera, and (job SL1) the SLAM map
        self.assertEqual([entry['name'] for entry in self.sim], [entry['name'] for entry in self.real] + ['overview', 'map'])
        self.assertEqual(self.sim[:-2], self.real)  # same topics, types and decoders, depth included

    def test_the_two_lists_hold_every_camera_state_and_depth_entry_and_nothing_else(self):
        names = [entry['name'] for entry in self.real]
        self.assertEqual(names, ['head_cam', 'wrist_l_cam', 'wrist_r_cam', 'wrist_l_depth', 'wrist_r_depth',
                                 'joint_states', 'odom', 'scan'])

    def test_the_depth_connections_only_listen(self):
        for entry in self.real + self.sim:
            if entry['name'].endswith('_depth'):
                self.assertEqual(entry['type'], 'ros_topic')
                self.assertTrue(entry['config']['is_client'])  # the agent subscribes; nothing is published

    def test_without_ros_the_sim_polls_only_the_colour_cameras_because_the_scene_server_has_no_depth_tile(self):
        names = [entry['name'] for entry in written(SG2_SIM, kind='http')]
        self.assertEqual(names, ['head_cam', 'wrist_l_cam', 'wrist_r_cam', 'overview'])  # depth is read by /rgbd, not shown

    def test_a_restart_rewrites_the_depth_names_and_keeps_the_users_connections(self):
        self.assertIn('wrist_l_depth', site_connections.all_names())
        self.assertIn('wrist_r_depth', site_connections.all_names())


if __name__ == '__main__':
    unittest.main()
