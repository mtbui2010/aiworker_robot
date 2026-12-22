"""The dashboard site of the REAL robot (location sg2_yujin): its three cameras, its read-only state, no command, no detector.
Pure data and files in a temp folder: no network, no ROS, no robot (offline_guard)."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import importlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from aiworker_robot import site
from aiworker_robot.configs import tasks

ROOT = Path(__file__).resolve().parents[1]
REAL = {'AIWORKER_REAL_ROBOT': '1'}  # what sim/scripts/run_real.sh gives the API
GOLDEN = Path(__file__).resolve().parent / 'data' / 'sim_site_golden.json'  # the sim's site as it was before the real site existed
REAL_CAMERAS = {  # camera name -> the topic on the robot (compressed: less Zenoh load) and the message type of it
    'head_cam': ('/zed/zed_node/rgb/image_rect_color/compressed', 'sensor_msgs/msg/CompressedImage'),
    'wrist_l_cam': ('/camera_left/camera_left/color/image_rect_raw/compressed', 'sensor_msgs/msg/CompressedImage'),
    'wrist_r_cam': ('/camera_right/camera_right/color/image_rect_raw/compressed', 'sensor_msgs/msg/CompressedImage'),
}
REAL_DEPTH = {  # the wrist depth tiles (job DE1): compressed too, but read by our own decoder (16-bit PNG), never by decode_imgmsg
    'wrist_l_depth': ('/camera_left/camera_left/depth/image_rect_raw/compressed', 'sensor_msgs/msg/CompressedImage'),
    'wrist_r_depth': ('/camera_right/camera_right/depth/image_rect_raw/compressed', 'sensor_msgs/msg/CompressedImage'),
}
REAL_STATE = {  # connection name -> (topic, message type)
    'joint_states': ('/joint_states', 'sensor_msgs/msg/JointState'),
    'odom': ('/odom', 'nav_msgs/msg/Odometry'),
    'scan': ('/scan', 'sensor_msgs/msg/LaserScan'),
}  # /estop/state is left out on purpose: the agent publishes it only on a change, so the entry would stay red
FORBIDDEN_WORDS = ('follow_joint_trajectory', 'joint_trajectory', 'cmd_vel', 'goal', 'command')  # nothing here may drive the robot


def written(env, kind='ros_topic', location=None):
    """Run site.write_site into a fresh folder; returns (config dir, connections of the location)."""
    tmp = tempfile.TemporaryDirectory()
    config_dir = site.write_site(tmp.name, kind=kind, env=env)
    folder = Path(config_dir) / 'locations' / (location or site.site_name(env))
    return tmp, config_dir, json.loads((folder / 'connections.json').read_text())


class RealSiteConnectionsTest(unittest.TestCase):
    def setUp(self):
        self.tmp, self.config_dir, self.connections = written(REAL)
        self.addCleanup(self.tmp.cleanup)
        self.by_name = {entry['name']: entry['config'] for entry in self.connections}

    def test_the_location_is_sg2_yujin_and_it_is_the_active_one(self):
        self.assertEqual(site.REAL_SITE, 'sg2_yujin')
        self.assertEqual(site.site_name(REAL), 'sg2_yujin')
        self.assertEqual((Path(self.config_dir) / 'common' / 'active_location').read_text().strip(), 'sg2_yujin')
        self.assertFalse((Path(self.config_dir) / 'locations' / site.SITE).exists())  # nothing of the sim's site

    def test_exactly_the_three_cameras_and_two_depth_tiles_with_the_real_topics_and_their_decoders(self):
        cameras = {name: config for name, config in self.by_name.items() if config.get('is_camera')}
        self.assertEqual(set(cameras), set(REAL_CAMERAS) | set(REAL_DEPTH))
        for name, (topic, interface) in REAL_CAMERAS.items():
            self.assertEqual((cameras[name]['conn_name'], cameras[name]['data_interface']), (topic, interface), name)
            self.assertEqual(cameras[name]['decode_func'], site.DECODE_IMAGE, name)
        for name, (topic, interface) in REAL_DEPTH.items():
            self.assertEqual((cameras[name]['conn_name'], cameras[name]['data_interface']), (topic, interface), name)
            self.assertEqual(cameras[name]['decode_func'], site.DECODE_DEPTH, name)

    def test_no_overview_camera_and_no_sim_topic(self):
        self.assertNotIn('overview', self.by_name)
        for config in self.by_name.values():
            self.assertFalse(config['conn_name'].startswith('/aiworker'), config['conn_name'])
            self.assertNotEqual(config.get('type'), 'http')

    def test_the_read_only_state_topics_are_connections_with_a_decoder_each(self):
        for name, (topic, interface) in REAL_STATE.items():
            config = self.by_name[name]
            self.assertEqual((config['conn_name'], config['data_interface']), (topic, interface), name)
            self.assertFalse(config.get('is_camera'), name)
            self.assertTrue(config['decode_func'].startswith('aiworker_robot.state_codecs:'), name)

    def test_the_list_is_the_three_cameras_the_two_depth_tiles_and_the_state_topics_and_nothing_else(self):
        listening = [name for name, config in self.by_name.items() if config['is_client']]
        self.assertEqual(sorted(listening), sorted([*REAL_CAMERAS, *REAL_DEPTH, *REAL_STATE]))
        self.assertEqual(sorted(set(self.by_name) - set(listening)), ['vla_arm_l_cmd', 'vla_arm_r_cmd'])  # vla_bin's

    def test_every_connection_but_vla_bins_two_guarded_publishers_only_listens(self):
        for entry in self.connections:
            if entry['name'] in ('vla_arm_l_cmd', 'vla_arm_r_cmd'):
                self.assertEqual(entry['config']['guard'], 'vla_arm', entry['name'])
                continue
            self.assertEqual(entry['type'], 'ros_topic', entry['name'])  # no action, no service, no publisher
            self.assertEqual(entry['config']['conn_type'], 'ros_topic')
            self.assertTrue(entry['config']['is_client'], entry['name'])  # the agent subscribes
            text = json.dumps(entry).lower()
            for word in FORBIDDEN_WORDS:
                self.assertNotIn(word, text, '%s mentions %s' % (entry['name'], word))

    def test_every_decoder_named_is_importable_from_here_or_is_the_agents_image_decoder(self):
        for config in [c for c in self.by_name.values() if c['is_client']]:  # a publisher has an encoder, no decoder
            module, _, function = config['decode_func'].partition(':')
            if module.startswith('robot_agent'):
                self.assertEqual(config['decode_func'], site.DECODE_IMAGE)
            else:
                self.assertTrue(callable(getattr(importlib.import_module(module), function)), config['decode_func'])

    def test_the_kind_of_the_sim_does_not_change_the_real_site(self):
        _tmp, _config, http = written(REAL, kind='http')
        self.addCleanup(_tmp.cleanup)
        self.assertEqual(http, self.connections)  # a real robot has no scene server to poll

    def test_a_connection_the_user_added_stays_across_starts(self):
        mine = {'type': 'visionserve', 'name': 'visionserve', 'config': {'agent_name': 'visionserve', 'url': 'http://vision:1'}}
        path = Path(self.config_dir) / 'locations' / 'sg2_yujin' / 'connections.json'
        path.write_text(json.dumps(self.connections + [mine]))
        site.write_site(Path(self.config_dir).parent, env=REAL)
        self.assertEqual(json.loads(path.read_text()), self.connections + [mine])

    def test_the_real_buttons_are_still_seeded(self):
        buttons = json.loads((Path(self.config_dir) / 'common' / 'buttons.json').read_text())
        self.assertIn('robot_disarm::', json.dumps(buttons))


class RealTopicDataTest(unittest.TestCase):
    def test_every_fact_says_where_it_comes_from(self):
        import yaml  # noqa: PLC0415
        data = yaml.safe_load((ROOT / 'aiworker_robot' / 'configs' / 'site_connections.yaml').read_text())['site_connections']
        facts = [data['locations']['real'], *data['connections'].values()]  # the real site = the common part
        for fact in facts:
            self.assertIn(fact.get('source'), ('sourced', 'assumed'), fact)
            self.assertTrue(fact.get('ref'), fact)


class SimSiteUnchangedTest(unittest.TestCase):
    def test_the_sim_site_is_what_it_was_before_the_real_site_existed(self):
        golden = json.loads(GOLDEN.read_text())
        for kind in ('ros_topic', 'http'):
            with tempfile.TemporaryDirectory() as tmp:
                config_dir = site.write_site(tmp, kind=kind, env={'ROBOT': 'ffw_bg2'})  # no AIWORKER_REAL_ROBOT; D1: the BG2 is named
                override = Path(config_dir) / 'locations' / site.SITE / 'skill_configs_override.json'
                now = {'active_location': (Path(config_dir) / 'common' / 'active_location').read_text(),
                       'connections': site.read_connections(config_dir),
                       'skill_configs_override': json.loads(override.read_text())}
            self.assertEqual(now, golden[kind], kind)

    def test_without_the_switch_the_site_is_aiworker_sim(self):
        # D1: the default robot is the SG2, so the BG2's site is chosen by naming the robot (the default's site: test_sg2_default.py)
        self.assertEqual((site.SITE, site.site_name({'ROBOT': 'ffw_bg2'})), ('aiworker_sim', 'aiworker_sim'))
        self.assertEqual(site.site_name({'ROBOT': 'ffw_bg2', 'AIWORKER_REAL_ROBOT': '0'}), 'aiworker_sim')


class DetectorCardTest(unittest.TestCase):
    def test_the_sim_declares_vlm_stt_and_detector(self):
        self.assertEqual(sorted(tasks.ai_cards_for({})), ['detector', 'stt', 'vla_bin', 'vlm'])
        self.assertEqual(tasks.ai_cards_for({}), tasks.AI_CARDS_ALL)

    def test_the_real_robot_declares_only_vlm_and_stt(self):
        self.assertEqual(sorted(tasks.ai_cards_for(REAL)), ['stt', 'vla_bin', 'vlm'])

    def test_the_module_follows_the_environment_when_robot_agent_reads_it(self):
        code = 'from aiworker_robot.configs import tasks; print(sorted(tasks.AI_CARDS))'
        for env_extra, expected in (({}, "['detector', 'stt', 'vla_bin', 'vlm']"), (REAL, "['stt', 'vla_bin', 'vlm']")):
            env = {key: value for key, value in os.environ.items() if key != 'AIWORKER_REAL_ROBOT'}
            env.update(env_extra, PYTHONPATH=str(ROOT))
            out = subprocess.run([sys.executable, '-B', '-c', code], env=env, capture_output=True, text=True, cwd=str(ROOT))
            self.assertEqual(out.stdout.strip(), expected, out.stderr)


class RealStartUsesRosTest(unittest.TestCase):
    def test_a_real_start_asks_for_ros_topics_and_never_falls_back_to_http(self):
        from aiworker_robot import serve  # noqa: PLC0415
        self.assertEqual(serve.requested_camera_kind('auto', REAL), 'ros_topic')  # no rclpy: choose_camera_kind then stops the start
        self.assertEqual(serve.requested_camera_kind('auto', {}), 'auto')  # the sim keeps its own rule
        self.assertEqual(serve.requested_camera_kind('http', {}), 'http')


class StateDecoderTest(unittest.TestCase):
    """Duck-typed messages: the decoders need no rclpy."""

    def test_joint_states(self):
        from aiworker_robot import state_codecs  # noqa: PLC0415
        msg = SimpleNamespace(name=['lift_joint', 'head_joint1'], position=(0.1, 0.2), velocity=(), effort=())
        out = state_codecs.decode_joint_states(msg)
        self.assertEqual((out['name'], out['position'], out['isdone']), (['lift_joint', 'head_joint1'], [0.1, 0.2], True))

    def test_odometry_gives_pose_and_yaw(self):
        from aiworker_robot import state_codecs  # noqa: PLC0415
        orientation = SimpleNamespace(x=0.0, y=0.0, z=0.7071068, w=0.7071068)  # 90 degrees
        pose = SimpleNamespace(pose=SimpleNamespace(position=SimpleNamespace(x=1.0, y=2.0), orientation=orientation))
        twist = SimpleNamespace(twist=SimpleNamespace(linear=SimpleNamespace(x=0.3), angular=SimpleNamespace(z=0.1)))
        out = state_codecs.decode_odom(SimpleNamespace(pose=pose, twist=twist))
        self.assertEqual((out['x'], out['y'], out['v'], out['w']), (1.0, 2.0, 0.3, 0.1))
        self.assertAlmostEqual(out['yaw'], 1.5707963, places=4)

    def test_scan_is_summarised_not_copied(self):
        from aiworker_robot import state_codecs  # noqa: PLC0415
        msg = SimpleNamespace(ranges=[float('inf'), 2.0, 0.5, float('nan')], range_min=0.1, range_max=10.0,
                              angle_min=-1.0, angle_max=1.0)
        out = state_codecs.decode_scan(msg)
        self.assertEqual((out['n'], out['nearest_m']), (4, 0.5))
        self.assertNotIn('ranges', out)

    def test_estop_state_reads_the_json_of_the_agent_and_keeps_other_text(self):
        from aiworker_robot import state_codecs  # noqa: PLC0415
        self.assertTrue(state_codecs.decode_estop(SimpleNamespace(data='{"estopped": true}'))['estopped'])
        self.assertFalse(state_codecs.decode_estop(SimpleNamespace(data='{"estopped": false}'))['estopped'])
        other = state_codecs.decode_estop(SimpleNamespace(data='released'))
        self.assertEqual((other['raw'], other['isdone']), ('released', True))


if __name__ == '__main__':
    unittest.main()
