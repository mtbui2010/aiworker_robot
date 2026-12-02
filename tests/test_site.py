"""The site folder robot_agent reads: the active location and a connections.json with the three scene cameras."""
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

    def test_connections_are_valid_json_with_the_three_cameras(self):
        path = self.config_dir / 'locations' / site.SITE / 'connections.json'
        connections = json.loads(path.read_text())
        self.assertEqual([c['name'] for c in connections], ['head_cam', 'wrist_l_cam', 'wrist_r_cam'])
        for conn in connections:
            self.assertEqual(conn['type'], 'http')
            self.assertTrue(conn['config']['is_camera'])
            self.assertEqual(conn['config']['method'], 'POST')
            self.assertEqual(conn['config']['url'], 'http://127.0.0.1:9123/camera/' + conn['name'])

    def test_read_connections_gives_back_what_was_written(self):
        self.assertEqual(site.read_connections(self.config_dir), site.camera_connections(9123))

    def test_default_port_is_the_humble_scene_port(self):
        self.assertIn(':9011/', site.camera_connections()[0]['config']['url'])


if __name__ == '__main__':
    unittest.main()
