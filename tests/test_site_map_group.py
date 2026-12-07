"""The MAP group (the Map tab and its Sim bar) reaches the dashboard: written to the SITE file, added to a site that already exists,
and listed by robot_agent's GET /skill-configs (it lists only the groups a file holds or the core knows, not every tasks.py group)."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import contextlib
import copy
import io
import json
import tempfile
import unittest
from unittest import mock

from aiworker_robot import site
from aiworker_robot.configs import tasks

PACKAGE = 'aiworker_robot'


class SiteMapGroupTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)  # the app's device thread may still write
        self.addCleanup(self.tmp.cleanup)
        self.config_dir = site.write_site(self.tmp.name)
        self.common_file = self.config_dir / 'common' / 'skill_configs.json'
        self.site_dir = self.config_dir / 'locations' / site.SITE
        self.site_file = self.site_dir / 'skill_configs_override.json'

    def start_again(self):
        """Another start of the sim on the same folder; returns what it printed."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            site.write_site(self.tmp.name)
        return out.getvalue()

    def read_site(self):
        return json.loads(self.site_file.read_text())

    def test_map_is_site_only_like_kcare_not_a_common_group(self):
        self.assertIn('MAP', tasks.CONFIG_LAYERS['required'])  # the picture and the pixel frame belong to the site
        self.assertNotIn('MAP', json.loads(self.common_file.read_text()))

    def test_a_fresh_start_writes_map_into_the_site_file(self):
        self.assertEqual(self.read_site(), {'ENV': tasks.ENV, 'MAP': tasks.MAP})

    def test_an_existing_site_without_map_gets_it_and_keeps_every_other_key(self):
        edited = {'ENV': {'my place': {'point': {'x': 1, 'y': 2, 'z': 3}}}, 'FIND_CONFIGS': {'trials': 7}, 'OTHER': {'a': 1}}
        self.site_file.write_text(json.dumps(edited))  # the owner's file as an older start left it
        common = json.loads(self.common_file.read_text())
        common['FIND_CONFIGS']['trials'] = 5  # an edit of the common file
        self.common_file.write_text(json.dumps(common))
        output = self.start_again()
        self.assertEqual(self.read_site(), {**edited, 'MAP': tasks.MAP})  # only MAP is new
        self.assertEqual(json.loads(self.common_file.read_text()), common)  # the common file is not touched
        self.assertEqual(output.count('MAP'), 1, output)  # one line says it

    def test_an_empty_site_file_gets_map_only(self):
        self.site_file.write_text('{}')  # what the owner's site holds
        self.start_again()
        self.assertEqual(self.read_site(), {'MAP': tasks.MAP})  # ENV is not forced back in: it is served from tasks.py

    def test_a_map_the_owner_already_has_is_kept(self):
        mine = copy.deepcopy(tasks.MAP)
        mine['image']['frame']['resolution'] = 0.01
        mine['confirm_goal'] = True
        saved = {'ENV': tasks.ENV, 'MAP': mine}
        self.site_file.write_text(json.dumps(saved))
        output = self.start_again()
        self.assertEqual(self.read_site(), saved)
        self.assertNotIn('MAP', output)  # nothing added, nothing said

    def test_a_second_start_changes_nothing_and_says_nothing(self):
        self.site_file.write_text(json.dumps({'ENV': tasks.ENV}))
        self.assertIn('MAP', self.start_again())  # the first start adds it
        first = self.site_file.read_text()
        self.assertEqual(self.start_again(), '')  # the next one has nothing to do
        self.assertEqual(self.site_file.read_text(), first)

    def test_a_site_file_that_is_not_json_is_left_alone_with_a_line_saying_so(self):
        self.site_file.write_text('{not json')
        output = self.start_again()
        self.assertEqual(self.site_file.read_text(), '{not json')
        self.assertIn('MAP', output)

    def test_the_served_groups_include_map_the_way_robot_agent_merges_the_layers(self):
        from robot_agent.core.config_manager import ConfigManager
        for start in ('fresh', 'old site without MAP'):
            with self.subTest(start):
                if start != 'fresh':
                    self.site_file.write_text(json.dumps({'ENV': tasks.ENV}))
                    self.start_again()
                manager = ConfigManager(self.site_dir, PACKAGE, common_dir=self.config_dir / 'common')
                manager.load_saved()
                served = manager.get_all()
                self.assertEqual(served['MAP'], tasks.MAP)
                self.assertEqual(manager.layers_view()['missing'], [])  # the Map tab's group is not reported missing

    def test_get_skill_configs_lists_map_with_what_the_map_tab_reads(self):
        from fastapi.testclient import TestClient
        from robot_agent.app_factory import create_app
        self.site_file.write_text(json.dumps({'ENV': tasks.ENV}))  # an older site: the start adds MAP
        self.start_again()
        self.enterContext(mock.patch.dict('os.environ', {'ROBOT_AGENT_ROS': 'off'}))  # a simulated robot needs no ROS
        self.enterContext(mock.patch('robot_agent.state._CURRENT', None))  # create_app sets a process-wide state
        self.enterContext(mock.patch('robot_agent.runtime._BOOTED', False))  # one app per process otherwise: another test made one
        self.enterContext(mock.patch('robot_agent.runtime._BOOT_ROBOT_PKG', None))
        client = TestClient(create_app(PACKAGE, config_dir=self.config_dir, location=site.SITE))
        groups = client.get('/skill-configs').json()
        self.assertIn('MAP', groups)
        shown = groups['MAP']  # the fields of robotapp's MapConfig (lib/types.ts) that this robot declares
        self.assertEqual(shown['sim'], {'agent': 'sim_command'})
        self.assertEqual(shown['pose']['agent'], 'sim_pose')
        self.assertEqual((shown['pose']['x'], shown['pose']['y']), ('pose.position.x', 'pose.position.y'))
        self.assertEqual(shown['image']['file'], 'map/topdown.png')
        picture = client.get('/config/locations/_active/files/' + shown['image']['file'])  # how the Map tab fetches it
        self.assertEqual(picture.status_code, 200)
        self.assertEqual(picture.headers['content-type'], 'image/png')


if __name__ == '__main__':
    unittest.main()
