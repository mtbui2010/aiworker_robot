"""The common / site config layers of the AI Worker (robot_agent docs/common_config.md): on, and nothing else changes."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import copy
import json
import tempfile
import unittest

from aiworker_robot import site
from aiworker_robot.configs import tasks

PACKAGE = 'aiworker_robot'
GROUPS = ('ENV', 'FIND_CONFIGS')  # the groups this robot declares in tasks.py


class ConfigLayersTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.config_dir = site.write_site(self.tmp.name)
        self.common_file = self.config_dir / 'common' / 'skill_configs.json'
        self.site_dir = self.config_dir / 'locations' / site.SITE

    def manager(self):
        from robot_agent.core.config_manager import ConfigManager
        return ConfigManager(self.site_dir, PACKAGE, common_dir=self.config_dir / 'common')

    def test_the_switch_is_on_and_env_is_site_only(self):
        self.assertTrue(tasks.CONFIG_LAYERS['merge'])
        self.assertIn('ENV', tasks.CONFIG_LAYERS['required'])

    def test_the_common_file_holds_the_shared_groups_and_not_the_site_only_ones(self):
        common = json.loads(self.common_file.read_text())
        self.assertEqual(common['FIND_CONFIGS'], tasks.FIND_CONFIGS)
        self.assertNotIn('ENV', common)

    def test_the_site_file_keeps_only_what_differs(self):
        saved = json.loads((self.site_dir / 'skill_configs_override.json').read_text())
        self.assertEqual(saved, {'ENV': tasks.ENV, 'MAP': tasks.MAP})  # the site-only groups; FIND_CONFIGS is common, not repeated

    def test_the_effective_config_equals_the_tasks_values(self):
        manager = self.manager()
        manager.load_saved()
        for name in GROUPS:  # before the layers these were the tasks values (no override file existed)
            self.assertEqual(manager.get(name), getattr(tasks, name), name)

    def test_a_site_key_overrides_one_key_of_the_common_group(self):
        manager = self.manager()
        manager.load_saved()
        override = {'FIND_CONFIGS': {'trials': 3}}
        (self.site_dir / 'skill_configs_override.json').write_text(json.dumps({'ENV': tasks.ENV, **override}))
        manager.reload_from(self.site_dir)
        expected = copy.deepcopy(tasks.FIND_CONFIGS)
        expected['trials'] = 3
        self.assertEqual(manager.get('FIND_CONFIGS'), expected)

    def test_a_second_start_keeps_the_users_edits(self):
        common = json.loads(self.common_file.read_text())
        common['FIND_CONFIGS']['trials'] = 5
        self.common_file.write_text(json.dumps(common))
        site.write_site(self.tmp.name)
        self.assertEqual(json.loads(self.common_file.read_text())['FIND_CONFIGS']['trials'], 5)

    def test_the_layers_route_answers_200_with_nothing_missing(self):
        from unittest import mock
        from fastapi.testclient import TestClient
        from robot_agent.app_factory import create_app
        self.enterContext(mock.patch.dict('os.environ', {'ROBOT_AGENT_ROS': 'off'}))  # a simulated robot needs no ROS
        # create_app sets a process-wide state: put it back so the tests after this one see none (as before)
        self.enterContext(mock.patch('robot_agent.state._CURRENT', None))
        client = TestClient(create_app(PACKAGE, config_dir=self.config_dir, location=site.SITE))
        answer = client.get('/skill-configs/layers')
        self.assertEqual(answer.status_code, 200, answer.text)
        body = answer.json()
        self.assertTrue(body['merge'])
        self.assertEqual(body['missing'], [])
        self.assertIn('FIND_CONFIGS', body['common'])


if __name__ == '__main__':
    unittest.main()
