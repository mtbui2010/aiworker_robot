"""The guards of the command connections, and vla_bin through node.agents: the messages equal those of its own rclpy node.

ROS is faked (robot_agent's FakeRos plus the trajectory messages): nothing can reach a robot."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from aiworker_robot import guards, site, site_connections, trajectory
from aiworker_robot.skills import _motion_client, _vla_io as io_
from aiworker_robot.skills.vla_bin import CONFIG, NAMES

try:
    import cv2  # noqa: F401
    from robot_agent.connect import stop_gate
    from robot_agent.connect.fake_ros import FakeRos
    from robot_agent.connect.guard import make_guard
    HAVE_AGENT = True
except ImportError:
    HAVE_AGENT = False

ARMED = {'armed': True, 'estopped': False, 'stale': False, 'link': 'ok'}


class Client:
    """The motion service as the guards and RosIO read it."""

    def __init__(self, **safety):
        self.safety, self.joints = dict(ARMED, **safety), {name: 0.0 for name in NAMES + ['head_joint1']}

    def fetch(self, path, body=None, keys=()):
        return dict(self.safety)

    def state(self):
        return {'joints': dict(self.joints)}

    def joint_state(self):
        return dict(self.joints)


def node_of(client, **agents):
    """A node whose safe_motion agent wraps `client`."""
    return types.SimpleNamespace(agents=dict(agents, safe_motion=types.SimpleNamespace(client=client)), cancel_requested=False)


def message_fields(topic, message):
    """Everything the arm controller reads of one published message."""
    point = message.points[0]
    return (topic, list(message.joint_names), len(message.points), list(point.positions),
            point.time_from_start.sec, point.time_from_start.nanosec, sorted(vars(message)), sorted(vars(point)))


@unittest.skipUnless(HAVE_AGENT, 'needs robot_agent and cv2')
class Ros(unittest.TestCase):
    """FakeRos with the message types of the arm commands."""

    def setUp(self):
        self.ros = FakeRos().install()
        self.addCleanup(self.ros.uninstall)
        duration = type('Duration', (), {'__init__': lambda me, sec=0, nanosec=0: me.__dict__.update(sec=sec, nanosec=nanosec)})
        trajectory_type = type('JointTrajectory', (), {'__init__': lambda me: me.__dict__.update(joint_names=[], points=[])})
        msgs = types.ModuleType('trajectory_msgs.msg')
        msgs.JointTrajectory = trajectory_type
        msgs.JointTrajectoryPoint = type('JointTrajectoryPoint', (), {})
        package = types.ModuleType('trajectory_msgs')
        package.msg = msgs
        sys.modules['builtin_interfaces.msg'].Duration = duration
        sys.modules['rclpy.action'].ActionServer = object  # node.py imports it; FakeRos has the client only
        patch = mock.patch.dict(sys.modules, {'trajectory_msgs': package, 'trajectory_msgs.msg': msgs})
        patch.start()
        self.addCleanup(patch.stop)
        self.had_node = 'robot_agent.connect.ros.node' in sys.modules
        self.addCleanup(self._forget_node)
        from robot_agent.connect.ros import node as ros_node  # bound to the fake rclpy
        self.ros_node, self.trajectory_type = ros_node, trajectory_type
        guards.register()

    def _forget_node(self):
        if not self.had_node:
            sys.modules.pop('robot_agent.connect.ros.node', None)

    def pub_agent(self, side, node, guard='vla_arm'):
        """A real TopicAgent as add_connect makes it from the site's entry."""
        topic = io_.COMMAND_TOPICS[side]
        agent = self.ros_node.TopicAgent(agent_name='vla_%s' % side, conn_name=topic, conn_type='pub',
                                         data_interface=self.trajectory_type,
                                         encode_func=trajectory.encode_joint_trajectory, **({'guard': guard} if guard else {}))
        agent.executor = sys.modules['rclpy'].create_node('t').create_publisher(self.trajectory_type, topic, 10)
        agent.node = node
        return agent

    def new_io(self, client):
        node = node_of(client)
        for side in ('left', 'right'):
            node.agents['vla_%s' % side] = self.pub_agent(side, node)
        io = io_.RosIO({}, NAMES, feed=object(), node=node)
        self.assertIsInstance(io.publisher, io_.AgentPublisher)
        return io


class SameMessages(Ros):
    def recorded(self):
        rng = np.random.default_rng(7)
        state, actions = np.zeros(16), []
        for _ in range(40):  # a walk inside the speed limit, some of it past a joint limit so the cut shows
            state = state + rng.uniform(-0.05, 0.06, 16)
            actions.append(state.astype(np.float32))
        return actions

    def run_actions(self, io, client, actions):
        io.safety_every_s = 0.0
        self.ros.published.clear()
        for action in actions:
            client.joints.update(zip(NAMES, (float(v) for v in action)))  # the arm follows
            io.send(action)
        io.hold(times=2, pause_s=0.0)
        return [message_fields(topic, message) for topic, message in self.ros.published]

    def test_the_new_path_publishes_what_the_old_rosio_published(self):
        actions = self.recorded()
        old_client, new_client = Client(), Client()
        old = io_.RosIO({}, NAMES, client=old_client, feed=object(), publisher=io_.RclpyPublisher(io_.COMMAND_TOPICS))
        before = self.run_actions(old, old_client, actions)
        after = self.run_actions(self.new_io(new_client), new_client, actions)
        self.assertEqual(len(before), 2 * len(actions) + 4)
        self.assertEqual(after, before)
        self.assertEqual(before[0][4:6], (0, 100000000))  # 0.1 s, as the teleop

    def test_a_disarmed_robot_gets_nothing_but_the_hold(self):
        client = Client(armed=False)
        io = self.new_io(client)
        with self.assertRaises(RuntimeError):
            io.publisher.publish('left', io_.SIDE_JOINTS['left'], [0.0] * 8)
        self.assertEqual(self.ros.published, [])
        io.hold(times=1, pause_s=0.0)  # as before: the hold goes out whatever the safety state
        self.assertEqual(len(self.ros.published), 2)

    def test_a_latched_agent_estop_stops_commands_but_not_the_hold(self):
        io = self.new_io(Client())
        with mock.patch.object(stop_gate, '_latched', lambda: True):
            with self.assertRaises(RuntimeError):
                io.publisher.publish('left', io_.SIDE_JOINTS['left'], [0.0] * 8)
            io.hold(times=1, pause_s=0.0)
        self.assertEqual(len(self.ros.published), 2)

    def test_without_guarded_connections_it_publishes_itself(self):
        client = Client()
        node = node_of(client)
        for side in ('left', 'right'):
            node.agents['vla_%s' % side] = self.pub_agent(side, node, guard=None)
        self.assertIsNone(io_.agent_publisher(node, io_.COMMAND_TOPICS))
        self.assertIsNone(io_.agent_publisher(node_of(client), io_.COMMAND_TOPICS))


class VlaArmGuard(Ros):
    def send(self, client, positions, joints=None, side='left'):
        agent = self.pub_agent(side, node_of(client))
        return agent.send({'joint_names': joints or io_.SIDE_JOINTS[side], 'positions': positions, 'time_s': 0.1})

    def test_a_far_target_is_cut_to_the_speed_of_one_goal(self):
        self.assertIsNone(self.send(Client(), [0.5, 0.5] + [0.0] * 6))  # 0.5 rad: under the jump limit, so sent, but slower
        self.assertAlmostEqual(self.ros.published[-1][1].points[0].positions[0], 0.1)  # 1 rad/s over the 0.1 s goal

    def test_a_jump_a_wrong_joint_or_a_bad_number_sends_nothing(self):
        jump = [CONFIG['max_jump'] + 0.05] + [0.0] * 7
        for reply in (self.send(Client(), jump), self.send(Client(), [float('nan')] * 8),
                      self.send(Client(), [0.0] * 8, joints=io_.SIDE_JOINTS['right']),
                      self.send(Client(estopped=True), [0.0] * 8), self.send(Client(stale=True), [0.0] * 8)):
            self.assertEqual((reply['isdone'], reply['code']), (False, 'guard'))
        self.assertEqual(self.ros.published, [])

    def test_a_gripper_has_no_jump_limit(self):
        self.assertIsNone(self.send(Client(), [0.0] * 7 + [1.0]))


class JointTrajectoryGuard(Ros):
    def agent(self, client, profile):
        agent = self.pub_agent('left', node_of(client), guard=None)
        agent.guard = guards.joint_trajectory_guard({}, profile=profile)
        return agent

    def profile(self, max_step=0.1, max_velocity=0.5):
        from aiworker_robot.real.profile import JointLimits, RealProfile
        joints = {name: JointLimits(name, 'revolute', -1.0, 1.0, max_velocity, max_step) for name in ('a', 'b')}
        return RealProfile('test', joints, {}, {}, {})

    def client(self, **safety):
        client = Client(**safety)
        client.joints = {'a': 0.0, 'b': 0.0}
        return client

    def test_the_step_is_clipped_in_direction_and_the_speed_is_kept(self):
        self.agent(self.client(), self.profile(max_step=0.1, max_velocity=0.1)).send(
            {'joint_names': ['a', 'b'], 'positions': [0.4, -0.2]})
        point = self.ros.published[-1][1].points[0]
        np.testing.assert_allclose(point.positions, [0.1, -0.05])
        self.assertEqual((point.time_from_start.sec, point.time_from_start.nanosec), (1, 0))  # 0.1 rad at 0.1 rad/s

    def test_no_speed_fact_no_step_fact_means_those_checks_are_off_and_said(self):
        with self.assertLogs('aiworker_robot.guards', 'WARNING') as logged:
            agent = self.agent(self.client(), self.profile(max_step=None, max_velocity=None))
        self.assertIn('max_step', ' '.join(logged.output))
        agent.send({'joint_names': ['a'], 'positions': [0.9]})
        point = self.ros.published[-1][1].points[0]
        self.assertEqual((point.positions, point.time_from_start.sec, point.time_from_start.nanosec), ([0.9], 0, 500000000))

    def test_disarmed_estopped_past_a_limit_or_unknown_is_refused(self):
        for client, data in ((self.client(armed=False), {'joint_names': ['a'], 'positions': [0.1]}),
                             (self.client(estopped=True), {'joint_names': ['a'], 'positions': [0.1]}),
                             (self.client(), {'joint_names': ['a'], 'positions': [1.5]}),
                             (self.client(), {'joint_names': ['z'], 'positions': [0.1]}),
                             (self.client(), {'joint_names': ['a', 'b'], 'positions': [0.1]})):
            self.assertFalse(self.agent(client, self.profile()).send(data)['isdone'], data)
        self.assertEqual(self.ros.published, [])

    def test_both_names_are_selectable_and_the_profile_of_the_robot_loads(self):
        for name in ('vla_arm', 'joint_trajectory'):
            with mock.patch.dict(os.environ, {'AIWORKER_PROFILE': 'ffw_sg2'}):  # the real robot's
                self.assertTrue(callable(make_guard(name, {})))


class SiteEntryBecomesAGuardedPublisher(Ros):
    def test_robot_agent_reads_the_sites_entry_as_a_pub_with_its_guard_and_encoder(self):
        from robot_agent.core.device_manager import DeviceManager
        made = []
        holder = types.SimpleNamespace(agents={})
        holder.add_agent = lambda **config: made.append(config) or holder.agents.__setitem__(config['agent_name'], object())
        string = types.SimpleNamespace(String=type('String', (), {}))
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(sys.modules, {'std_msgs.msg': mock.Mock(**vars(string))}), \
                mock.patch.object(DeviceManager, '_get_ros_node', lambda me: holder):
            manager = DeviceManager(Path(folder))
            entry = site.real_connections()[-1]
            _, error = manager.add_connect(entry['type'], entry['name'], dict(entry['config']))
        self.assertEqual(error, '')
        config = made[0]
        self.assertEqual((config['conn_type'], config['guard'], config['conn_name']),
                         ('pub', 'vla_arm', io_.COMMAND_TOPICS['right']))
        self.assertIs(config['encode_func'], trajectory.encode_joint_trajectory)
        self.assertIs(config['data_interface'], self.trajectory_type)


class Cameras(unittest.TestCase):
    def agent(self, topic, image, age=0.0):
        return types.SimpleNamespace(conn_type='sub', conn_name=topic, rev_time=time.time() - age, rev_data={'im': image})

    def test_a_camera_with_a_connection_on_its_topic_uses_it_and_the_others_their_own_subscription(self):
        image = np.zeros((2, 2, 3), np.uint8)
        wrist = CONFIG['cameras']['wrist_l']
        made = []
        feed = io_.agent_feed(node_of(None, cam=self.agent(wrist, image)), CONFIG['cameras'],
                              lambda topics: made.append(topics) or types.SimpleNamespace(newest=lambda name: b''))
        self.assertIs(feed.frame('wrist_l'), image)
        self.assertEqual(sorted(made[0]), ['head', 'wrist_r'])

    def test_a_silent_connection_is_an_error_not_an_old_picture(self):
        feed = io_.AgentFeed({'head': self.agent('t', 1, age=io_.FRAME_MAX_AGE_S + 1)})
        with self.assertRaises(LookupError):
            feed.frame('head')

    def test_the_site_head_camera_is_not_the_topic_of_the_training_data(self):
        topics = {spec['topic'] for spec in site_connections.entries_for('real').values()}
        self.assertNotIn(CONFIG['cameras']['head'], topics)  # so the head keeps its own subscription


class SiteEntries(unittest.TestCase):
    def test_the_real_site_has_two_guarded_publishers_on_vlas_topics_and_the_sim_none(self):
        commands = {entry['name']: entry['config'] for entry in site.real_connections() if not entry['config']['is_client']}
        self.assertEqual({config['conn_name'] for config in commands.values()}, set(io_.COMMAND_TOPICS.values()))
        for config in commands.values():
            self.assertEqual((config['guard'], config['data_interface']), ('vla_arm', 'trajectory_msgs/msg/JointTrajectory'))
        self.assertTrue(all(entry['config']['is_client'] for entry in site.sg2_sim_connections()))


if __name__ == '__main__':
    unittest.main()
