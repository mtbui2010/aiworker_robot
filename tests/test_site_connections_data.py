"""One data file (configs/site_connections.yaml) writes the connections of the real site (sg2_yujin) and the SG2 sim site (sg2_sim).
Pure data and files in a temp folder: no network, no ROS, no robot (offline_guard)."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import importlib
import json
import tempfile
import unittest
from pathlib import Path

import yaml

from aiworker_robot import profile as facts
from aiworker_robot import real_topics, site, site_connections
from aiworker_robot.configs import tasks

ROOT = Path(__file__).resolve().parents[1]
REAL = {'AIWORKER_REAL_ROBOT': '1'}  # the real robot's API
SG2_SIM = {'ROBOT': 'ffw_sg2'}  # the SG2 in the MuJoCo sim
BG2_SIM = {'ROBOT': 'ffw_bg2'}  # the BG2 in the MuJoCo sim: its site is unchanged
FORBIDDEN_WORDS = ('follow_joint_trajectory', 'joint_trajectory', 'cmd_vel', 'goal', 'command')  # nothing here may drive a robot
GOLDEN = Path(__file__).resolve().parent / 'data' / 'sim_site_golden.json'  # the BG2 sim's site, as it was


def written(env, **kwargs):
    """Run site.write_site into a fresh folder; returns (temp dir, config dir, the connections.json list of the location)."""
    tmp = tempfile.TemporaryDirectory()
    config_dir = site.write_site(tmp.name, env=env, **kwargs)
    path = Path(config_dir) / 'locations' / site.site_name(env) / 'connections.json'
    return tmp, Path(config_dir), json.loads(path.read_text())


class DataFileTest(unittest.TestCase):
    def setUp(self):
        self.raw = yaml.safe_load(site_connections.DATA_FILE.read_text())['site_connections']

    def test_every_fact_says_where_it_comes_from(self):
        facts = [*self.raw['locations'].values(), *self.raw['connections'].values(), *self.raw['sim_only'].values()]
        for fact in facts:
            self.assertIn(fact.get('source'), ('sourced', 'assumed'), fact)
            self.assertTrue(fact.get('ref'), fact)

    def test_every_entry_names_its_backend_and_it_is_a_known_kind(self):
        for name, fact in {**self.raw['connections'], **self.raw['sim_only']}.items():
            self.assertIn(fact.get('backend'), site.KINDS, name)

    def test_the_locations_are_the_real_and_the_sim_site_with_a_note_each(self):
        self.assertEqual((site_connections.location('real')['name'], site_connections.location('sim')['name']),
                         ('sg2_yujin', 'sg2_sim'))
        for which in ('real', 'sim'):
            self.assertTrue(site_connections.location(which)['backend'], which)

    def test_the_overview_camera_is_only_in_the_sim_only_section(self):
        self.assertEqual(list(self.raw['sim_only']), ['overview', 'map'])  # job SL1 added the SLAM map after the overview camera
        self.assertNotIn('overview', self.raw['connections'])
        overview = next(cam for cam in facts.load_body('ffw_bg2').cameras if cam.name == 'overview')  # job AB: was camera_topics.topic_for
        self.assertEqual(self.raw['sim_only']['overview']['value']['topic'], overview.topic.value + '/compressed')

    def test_every_decoder_named_is_importable(self):
        for name, spec in site_connections.entries_for('sim').items():
            module, _, function = spec['decode'].partition(':')
            try:
                imported = importlib.import_module(module)
            except ImportError:
                if module.startswith('robot_agent'):
                    self.skipTest('robot_agent is not importable in this Python')  # the agent's decoder: not ours to import
                raise
            self.assertTrue(callable(getattr(imported, function)), '%s: %s' % (name, spec['decode']))

    def test_the_image_decoder_is_the_one_site_py_names(self):
        for name, spec in site_connections.entries_for('sim').items():
            if spec.get('camera'):  # a depth tile (16-bit PNG) has its own decoder, the colour cameras the agent's
                self.assertEqual(spec['decode'], site.DECODE_DEPTH if spec.get('depth') else site.DECODE_IMAGE, name)

    def test_the_layers_match_tasks_py(self):
        self.assertEqual(sorted(tasks.CONFIG_LAYERS['required']), ['ENV', 'MAP'])  # the site part (ENV, MAP) is declared there


class ThinViewsTest(unittest.TestCase):
    def test_the_thin_view_reads_the_one_data_file(self):  # job AB: camera_topics.py is gone, real_topics.py is the one view left
        self.assertEqual(real_topics.DATA_FILE, site_connections.DATA_FILE)
        self.assertFalse((ROOT / 'aiworker_robot' / 'configs' / 'real_topics.yaml').exists())
        self.assertFalse((ROOT / 'aiworker_robot' / 'configs' / 'camera_topics.yaml').exists())

    def test_real_topics_keeps_its_public_shape(self):
        data = real_topics.load()
        self.assertEqual(real_topics.location(), 'sg2_yujin')
        self.assertEqual(list(data['cameras']), ['head_cam', 'wrist_l_cam', 'wrist_r_cam'])
        self.assertEqual(list(data['state']), ['joint_states', 'odom', 'scan'])
        self.assertEqual(set(data['cameras']['head_cam']), {'topic', 'interface'})
        self.assertEqual(set(data['state']['odom']), {'topic', 'interface', 'decode'})


class SiteChoiceTest(unittest.TestCase):
    def test_the_site_follows_the_robot_and_the_backend(self):
        self.assertEqual(site.site_name(REAL), 'sg2_yujin')
        self.assertEqual(site.site_name({**REAL, **BG2_SIM}), 'sg2_yujin')  # the real robot is the SG2, whatever ROBOT says
        self.assertEqual(site.site_name(SG2_SIM), 'sg2_sim')
        self.assertEqual(site.site_name({'ROBOT': 'ffw_sg2_pi05'}), 'sg2_sim')
        self.assertEqual(site.site_name(BG2_SIM), 'aiworker_sim')

    def test_without_ROBOT_the_default_variant_of_robot_yaml_decides(self):
        self.assertEqual(site.site_name({}), site.site_name({'ROBOT': site.default_variant()}))


class SameConnectionsTest(unittest.TestCase):
    def setUp(self):
        self.real_tmp, self.real_dir, self.real = written(REAL)
        self.sim_tmp, self.sim_dir, self.sim = written(SG2_SIM)
        self.addCleanup(self.real_tmp.cleanup)
        self.addCleanup(self.sim_tmp.cleanup)

    def test_the_sim_list_is_the_real_list_plus_the_sim_only_overview_and_map(self):
        listening = [entry for entry in self.real if entry['config']['is_client']]  # vla_bin's publishers are real only
        self.assertEqual([entry['name'] for entry in self.sim], [entry['name'] for entry in listening] + ['overview', 'map'])
        self.assertEqual(self.sim[:-2], listening)  # same topics, types, decoders: equal entry by entry
        self.assertEqual([entry['name'] for entry in self.sim[-2:]], ['overview', 'map'])

    def test_each_site_is_its_own_location_and_the_active_one(self):
        for config_dir, name in ((self.real_dir, 'sg2_yujin'), (self.sim_dir, 'sg2_sim')):
            self.assertEqual((config_dir / 'common' / 'active_location').read_text().strip(), name)
            self.assertEqual([path.name for path in (config_dir / 'locations').iterdir()], [name])  # no aiworker_sim

    def test_the_common_part_is_the_same_file_for_both(self):
        names = ('skill_configs.json',)
        for name in names:
            self.assertEqual((self.real_dir / 'common' / name).read_text(), (self.sim_dir / 'common' / name).read_text())

    def test_the_site_part_holds_only_the_site_only_groups(self):
        saved = json.loads((self.sim_dir / 'locations' / 'sg2_sim' / 'skill_configs_override.json').read_text())
        self.assertEqual(saved, {'ENV': tasks.ENV, 'MAP': tasks.MAP})

    def test_nothing_can_drive_a_robot(self):
        guarded = {'vla_arm_l_cmd', 'vla_arm_r_cmd'}  # the real site's only publishers, each with its guard
        self.assertEqual({e['name'] for e in self.real if e['config'].get('guard') == 'vla_arm'}, guarded)
        for connections in ([e for e in self.real if e['name'] not in guarded], self.sim):
            for entry in connections:
                self.assertEqual(entry['type'], 'ros_topic', entry['name'])  # no action, no service, no publisher
                self.assertTrue(entry['config']['is_client'], entry['name'])  # the agent only subscribes
                text = json.dumps(entry).lower()
                for word in FORBIDDEN_WORDS:
                    self.assertNotIn(word, text, '%s mentions %s' % (entry['name'], word))

    def test_the_topics_are_the_real_ones_not_the_bg2_sim_ones(self):
        for entry in self.sim[:-2]:  # without the sim-only overview camera and map
            self.assertFalse(entry['config']['conn_name'].startswith('/aiworker'), entry['name'])


class SimKindTest(unittest.TestCase):
    def test_without_ros_the_sg2_sim_polls_its_cameras_and_has_no_state_entries(self):
        tmp, _config, connections = written(SG2_SIM, kind='http')
        self.addCleanup(tmp.cleanup)
        self.assertEqual([(entry['name'], entry['type']) for entry in connections],
                         [('head_cam', 'http'), ('wrist_l_cam', 'http'), ('wrist_r_cam', 'http'), ('overview', 'http')])

    def test_a_misspelt_kind_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(ValueError):
            site.write_site(tmp, kind='webrtc', env=SG2_SIM)


class UserConnectionTest(unittest.TestCase):
    MINE = {'type': 'visionserve', 'name': 'visionserve', 'config': {'agent_name': 'visionserve', 'url': 'http://vision:1'}}

    def test_a_connection_the_user_added_stays_across_starts_on_both_sites(self):
        for env, name in ((SG2_SIM, 'sg2_sim'), (REAL, 'sg2_yujin')):
            tmp, config_dir, connections = written(env)
            self.addCleanup(tmp.cleanup)
            path = config_dir / 'locations' / name / 'connections.json'
            path.write_text(json.dumps(connections + [self.MINE]))
            site.write_site(tmp.name, env=env)
            self.assertEqual(json.loads(path.read_text()), connections + [self.MINE], name)

    def test_switching_the_kind_drops_our_old_entries_and_keeps_the_users(self):
        tmp, config_dir, connections = written(SG2_SIM)
        self.addCleanup(tmp.cleanup)
        path = config_dir / 'locations' / 'sg2_sim' / 'connections.json'
        path.write_text(json.dumps(connections + [self.MINE]))
        site.write_site(tmp.name, kind='http', env=SG2_SIM)
        names = [entry['name'] for entry in json.loads(path.read_text())]
        self.assertEqual(names, ['head_cam', 'wrist_l_cam', 'wrist_r_cam', 'overview', 'visionserve'])  # no joint_states left over


class Bg2SiteIsTheGoldenOneTest(unittest.TestCase):  # job AB: was Bg2SiteUnchangedTest; the golden's ros_topic part has the new topics
    def test_the_bg2_sim_site_is_the_golden_one(self):
        golden = json.loads(GOLDEN.read_text())
        for kind in ('ros_topic', 'http'):
            with tempfile.TemporaryDirectory() as tmp:
                config_dir = site.write_site(tmp, kind=kind, env=BG2_SIM)
                override = Path(config_dir) / 'locations' / site.SITE / 'skill_configs_override.json'
                now = {'active_location': (Path(config_dir) / 'common' / 'active_location').read_text(),
                       'connections': site.read_connections(config_dir),
                       'skill_configs_override': json.loads(override.read_text())}
            self.assertEqual(now, golden[kind], kind)


class Bg2SiteMigrationTest(unittest.TestCase):
    """A run folder written before job AB holds the old Image connections under the same names: the next start replaces them."""
    OLD = [{'type': 'ros_topic', 'name': name, 'config': {'conn_name': '/aiworker/%s/image_raw' % name, 'agent_name': name}}
           for name in ('head_cam', 'wrist_l_cam', 'wrist_r_cam', 'overview')]
    MINE = UserConnectionTest.MINE

    def test_the_old_topics_are_replaced_and_the_users_connection_stays(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'configs' / 'locations' / site.SITE / 'connections.json'
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(self.OLD + [self.MINE]))
            site.write_site(tmp, env=BG2_SIM)
            found = json.loads(path.read_text())
        self.assertNotIn('image_raw', json.dumps(found).replace('image_rect_raw', ''))
        self.assertEqual([entry['name'] for entry in found][-1], 'visionserve')
        self.assertEqual(found[-1], self.MINE)
        self.assertIn('joint_states', [entry['name'] for entry in found])

    def test_switching_to_http_drops_the_state_and_depth_entries_but_keeps_the_users(self):
        with tempfile.TemporaryDirectory() as tmp:
            config_dir = site.write_site(tmp, env=BG2_SIM)
            path = config_dir / 'locations' / site.SITE / 'connections.json'
            path.write_text(json.dumps(json.loads(path.read_text()) + [self.MINE]))
            site.write_site(tmp, kind='http', env=BG2_SIM)
            names = [entry['name'] for entry in json.loads(path.read_text())]
        self.assertEqual(names, ['head_cam', 'wrist_l_cam', 'wrist_r_cam', 'overview', 'visionserve'])


class ApiGetsTheRobotTest(unittest.TestCase):
    def test_run_scene_passes_ROBOT_to_the_api_so_it_can_choose_the_site(self):
        text = (ROOT / 'sim' / 'scripts' / 'run_scene.sh').read_text()
        start_api = text[text.index('start_api() {'):text.index('start() {')]
        self.assertIn('ROBOT="$ROBOT"', start_api)


if __name__ == '__main__':
    unittest.main()
