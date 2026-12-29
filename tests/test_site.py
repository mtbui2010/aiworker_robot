"""The site folder robot_agent reads: the active location and a connections.json with the four scene cameras."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import json
import tempfile
import unittest
from pathlib import Path

from aiworker_robot import site


class SiteTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.config_dir = site.write_site(self.tmp.name, scene_port=9123)

    def test_active_location_names_the_site(self):
        text = (self.config_dir / 'common' / 'active_location').read_text()
        self.assertEqual(text.strip(), site.SITE)

    def test_connections_are_valid_json_with_the_cameras_depth_and_joint_states(self):  # job AB: was the four cameras
        path = self.config_dir / 'locations' / site.SITE / 'connections.json'
        connections = json.loads(path.read_text())
        self.assertEqual([c['name'] for c in connections],
                         ['head_cam', 'wrist_l_cam', 'wrist_r_cam', 'wrist_l_depth', 'wrist_r_depth', 'joint_states', 'overview'])

    def test_default_cameras_are_live_compressed_ros_topics_of_the_real_robots_names(self):  # job AB: was /aiworker/<cam>/image_raw
        topics = {'head_cam': '/zed/zed_node/rgb/image_rect_color/compressed',
                  'wrist_l_cam': '/camera_left/camera_left/color/image_rect_raw/compressed',
                  'wrist_r_cam': '/camera_right/camera_right/color/image_rect_raw/compressed',
                  'overview': '/sim_overview/color/image_rect_raw/compressed'}
        for conn in site.camera_connections():
            if conn['name'] not in topics:  # the depth tiles and the joint states: tested with the data file
                continue
            config = conn['config']
            self.assertEqual(conn['type'], 'ros_topic')
            self.assertTrue(config['is_camera'])
            self.assertEqual(config['conn_name'], topics[conn['name']])
            self.assertEqual(config['conn_type'], 'ros_topic')
            self.assertTrue(config['is_client'])
            self.assertEqual(config['agent_name'], conn['name'])
            self.assertEqual(config['data_interface'], 'sensor_msgs/msg/CompressedImage')
            self.assertEqual(config['decode_func'], 'robot_agent.connect.ros.codecs:decode_imgmsg')  # module:function, not inline code

    def test_no_connection_of_the_bg2_sim_reads_the_old_image_topic(self):
        for conn in site.camera_connections():
            self.assertNotIn('image_raw', conn['config']['conn_name'].replace('image_rect_raw', ''), conn['name'])
            self.assertFalse(conn['config']['conn_name'].startswith('/aiworker'), conn['name'])

    def test_the_http_option_keeps_the_on_demand_shape(self):
        connections = site.camera_connections(9123, kind='http')
        self.assertEqual([c['name'] for c in connections], list(site.CAMERAS))
        for conn in connections:
            self.assertEqual(conn['type'], 'http')
            self.assertTrue(conn['config']['is_camera'])
            self.assertEqual(conn['config']['method'], 'POST')
            self.assertEqual(conn['config']['url'], 'http://127.0.0.1:9123/camera/' + conn['name'])

    def test_write_site_writes_the_chosen_kind(self):
        with tempfile.TemporaryDirectory() as other:
            config_dir = site.write_site(other, scene_port=9123, kind='http')
            self.assertEqual({c['type'] for c in site.read_connections(config_dir)}, {'http'})

    def test_an_unknown_kind_is_refused(self):
        with self.assertRaises(ValueError):
            site.camera_connections(kind='webrtc')

    def test_read_connections_gives_back_what_was_written(self):
        self.assertEqual(site.read_connections(self.config_dir), site.camera_connections(9123))

    def test_default_port_is_the_humble_scene_port(self):
        self.assertIn(':22021/', site.camera_connections(kind='http')[0]['config']['url'])


if __name__ == '__main__':
    unittest.main()
