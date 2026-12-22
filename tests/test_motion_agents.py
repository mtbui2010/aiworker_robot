"""The skills reach the robot through node.agents['safe_motion']; on the real robot the motion service runs inside the API process.

Fakes only: the real service on a FakeLink, no socket, no ROS, no robot."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import tempfile
import types
import unittest
from unittest import mock

from body_needed import needs_body  # noqa: E402

from aiworker_robot import motion_attach
from aiworker_robot.real import inproc
from aiworker_robot.skills import _motion_client, arm, lift, robot_safety

FAKE_ARGS = '--link fake --profile ffw_sg2 --latch-dir %s'


def node_with(client):
    """A node as robot_agent gives it to a skill, with our agent in it."""
    node = types.SimpleNamespace(agents={})
    motion_attach.put(node, client)
    return node


class Mode(unittest.TestCase):
    def test_http_is_the_default_until_inproc_has_run_on_the_robot(self):
        self.assertEqual(inproc.motion_mode({'AIWORKER_REAL_ROBOT': '1'}), 'http')
        self.assertEqual(inproc.motion_mode({}), 'http')

    def test_the_switch_wins_and_a_wrong_word_is_refused(self):
        self.assertEqual(inproc.motion_mode({'AIWORKER_REAL_ROBOT': '1', 'AIWORKER_MOTION': 'http'}), 'http')
        self.assertEqual(inproc.motion_mode({'AIWORKER_MOTION': 'inproc'}), 'inproc')
        with self.assertRaises(ValueError):
            inproc.motion_mode({'AIWORKER_MOTION': 'htp'})

    def test_inproc_off_the_real_robot_needs_an_explicit_link(self):
        with self.assertRaises(ValueError):
            inproc.service_args({})  # no --link: it would open the robot's ROS link from a sim process
        self.assertIn('--link', inproc.service_args({'AIWORKER_MOTION_ARGS': '--link fake'}))
        self.assertIn('--kinematics', inproc.service_args({'AIWORKER_REAL_ROBOT': '1'}))


@needs_body
class InProcess(unittest.TestCase):
    def setUp(self):
        latch = tempfile.mkdtemp(prefix='inproc_latch_')
        env = {'AIWORKER_REAL_ROBOT': '1', 'AIWORKER_MOTION_ARGS': FAKE_ARGS % latch}
        self.motion = inproc.start(env)
        self.addCleanup(self.motion.close)
        self.addCleanup(_motion_client.use_dispatch, None)
        _motion_client.use_dispatch(self.motion.dispatch)

    def test_it_starts_disarmed_and_takes_no_port(self):
        self.assertFalse(_motion_client.motion().fetch('/safety')['armed'])
        self.assertEqual(self.motion.service._server.socket.fileno(), -1)  # the socket is closed: nothing listens

    def test_a_move_is_refused_until_armed_then_runs(self):
        node = node_with(_motion_client.make_client())
        refused = lift.lift(node, inputs=-0.01)
        self.assertFalse(refused['isdone'])
        self.assertIn('disarmed', refused['msg'])
        self.assertTrue(robot_safety.robot_arm(node, by='operator')['isdone'])
        self.assertTrue(lift.lift(node, inputs=-0.01)['isdone'])
        self.assertTrue(arm.arm_joints(node)['isdone'])

    def test_stop_disarm_and_status_work(self):
        node = node_with(_motion_client.make_client())
        self.assertTrue(robot_safety.robot_stop(node)['isdone'])
        self.assertTrue(robot_safety.robot_disarm(node)['isdone'])
        self.assertFalse(robot_safety.robot_safety(node)['armed'])

    def test_the_estop_latches_and_the_adapter_hooks_reach_the_same_service(self):
        from aiworker_robot.configs.adapter import Adapter
        hooks = Adapter()
        self.assertTrue(hooks.estop()['isdone'])
        self.assertTrue(_motion_client.make_client().fetch('/safety')['estopped'])
        self.assertIn('armed', hooks.safety_status())
        self.assertTrue(hooks.estop_clear()['isdone'])
        self.assertFalse(_motion_client.make_client().fetch('/safety')['estopped'])

    def test_disarm_now_is_what_the_exit_signal_does(self):
        _motion_client.make_client().fetch('/arm', {})
        self.motion.stop_now()
        self.assertFalse(_motion_client.make_client().fetch('/safety')['armed'])


class Helper(unittest.TestCase):
    """motion(node): the agent's client, else a client of the process (CLI, tests)."""

    def test_the_agents_client_is_used(self):
        client = _motion_client.MotionClient('http://127.0.0.1:1')
        self.assertIs(_motion_client.motion(node_with(client)), client)

    def test_without_a_node_or_agent_a_client_is_made(self):
        for node in (None, types.SimpleNamespace(), types.SimpleNamespace(agents={})):
            self.assertIsInstance(_motion_client.motion(node), _motion_client.MotionClient)

    def test_options_give_a_copy_and_leave_the_agents_client_alone(self):
        client = _motion_client.MotionClient('http://127.0.0.1:1')
        other = _motion_client.motion(node_with(client), noun='scene server', hint_404='')
        self.assertEqual((other.noun, other.hint_404, other.url), ('scene server', '', client.url))
        self.assertEqual(client.noun, 'motion server')

    def test_the_skill_sends_the_same_request_through_the_agent(self):
        sent = []
        client = _motion_client.MotionClient('http://127.0.0.1:1')
        with mock.patch.object(client, '_request', lambda path, body=None, timeout=None: sent.append((path, body))
                               or {'success': True, 'message': 'ok'}):
            self.assertTrue(robot_safety.robot_stop(node_with(client))['isdone'])
        self.assertEqual(sent, [('/stop', {})])


class Attach(unittest.TestCase):
    def test_the_agent_lands_on_the_node_that_exists(self):
        dm = types.SimpleNamespace(_ros_node=types.SimpleNamespace(agents={}))
        motion_attach.attach(dm, object(), ros=True)
        self.assertIn('safe_motion', dm._ros_node.agents)

    def test_the_agent_joins_a_node_made_later(self):
        node = types.SimpleNamespace(agents={})
        dm = types.SimpleNamespace(_ros_node=None)

        def make():
            dm._ros_node = node
            return node
        dm._get_ros_node = make
        motion_attach.attach(dm, object(), ros=True)
        self.assertEqual(node.agents, {})
        dm._get_ros_node()
        self.assertIn('safe_motion', node.agents)

    def test_without_ros_and_without_a_node_nothing_is_made(self):
        dm = types.SimpleNamespace(_ros_node=None)
        motion_attach.attach(dm, object(), ros=False)
        self.assertIsNone(dm._ros_node)


class Latch(unittest.TestCase):
    def test_the_real_services_estop_key_latches_the_agent_too(self):
        from aiworker_robot import serve
        pressed = []
        estop = types.SimpleNamespace(latched=lambda: False, press=pressed.append)
        client = types.SimpleNamespace(health=lambda: {'ok': True, 'estop': True, 'unsupported': []})
        with mock.patch.object(_motion_client, 'make_client', lambda **kw: client), \
                mock.patch.object(_motion_client, '_estop', lambda: estop), \
                mock.patch.dict(os.environ):
            serve.latch_like_scene_server()
        self.assertEqual(pressed, [None])


if __name__ == '__main__':
    unittest.main()
