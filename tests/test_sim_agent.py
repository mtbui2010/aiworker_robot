"""The device agents the Map tab's Sim bar talks to through robot_agent (POST /agent/<name>/send): what they send to the scene
server and how they answer, and that they are put where robot_agent looks (`dm._ros_node.agents`). A fake scene server."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import contextlib
import io
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from unittest import mock

from aiworker_robot import sim_agent
from aiworker_robot.configs import tasks


class FakeSceneServer:
    """POST /sim/command on a loopback port: records the bodies, answers `reply` (or a status)."""

    def __init__(self, reply=None, status=200):
        self.bodies, self.reply, self.status = [], reply or {'ok': True}, status
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                owner.path = self.path
                owner.bodies.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
                data = json.dumps(owner.reply).encode()
                self.send_response(owner.status)
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                return None

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.url = 'http://127.0.0.1:%d' % self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class AgentTest(unittest.TestCase):
    def serve(self, **kwargs):
        fake = FakeSceneServer(**kwargs)
        self.addCleanup(fake.close)
        return fake

    def test_the_command_goes_to_sim_command_of_the_scene_server_and_isdone_follows_ok(self):
        fake = self.serve(reply={'ok': True, 'msg': 'done'})
        answer = sim_agent.SimCommandAgent(fake.url).send({'cmd': 'reset', 'what': 'objects'})
        self.assertEqual(fake.path, '/sim/command')
        self.assertEqual(fake.bodies, [{'cmd': 'reset', 'what': 'objects'}])
        self.assertEqual((answer['isdone'], answer['msg']), (True, 'done'))

    def test_a_refusal_of_the_scene_server_is_isdone_false_with_its_words(self):
        fake = self.serve(reply={'ok': False, 'msg': 'not reset: a motion is running'})
        answer = sim_agent.SimCommandAgent(fake.url).send({'cmd': 'reset', 'what': 'all'})
        self.assertFalse(answer['isdone'])
        self.assertIn('motion is running', answer['msg'])

    def test_an_error_status_is_isdone_false_and_never_raises(self):
        fake = self.serve(reply={'error': 'send a JSON object'}, status=400)
        answer = sim_agent.SimCommandAgent(fake.url).send({'cmd': 'state'})
        self.assertEqual((answer['isdone'], answer['ok']), (False, False))
        self.assertIn('400', answer['msg'])

    def test_a_scene_server_that_is_not_there_is_isdone_false_with_a_message(self):
        fake = FakeSceneServer()
        fake.close()  # its port is now closed
        answer = sim_agent.SimCommandAgent(fake.url).send({'cmd': 'state'})
        self.assertFalse(answer['isdone'])
        self.assertIn('scene server', answer['msg'])

    def test_the_command_agent_can_also_be_read_without_sending_a_command_of_its_own(self):
        fake = self.serve(reply={'ok': True, 'objects': []})
        self.assertEqual(sim_agent.SimCommandAgent(fake.url).get()['objects'], [])
        self.assertEqual(fake.bodies, [{'cmd': 'state'}])

    def test_the_pose_agent_reads_the_robot_from_state_in_the_shape_of_the_map_config(self):
        fake = self.serve(reply={'ok': True, 'robot': {'pos': [0.0055, 0.0, 1.33], 'yaw_deg': 90.0}})
        value = sim_agent.SimPoseAgent(fake.url).get()
        self.assertTrue(value['isdone'])
        self.assertEqual(value['pose']['position'], {'x': 0.0055, 'y': 0.0, 'z': 1.33})
        orientation = value['pose']['orientation']  # 90 degrees about z
        self.assertAlmostEqual(orientation['z'], 0.70711, places=4)
        self.assertAlmostEqual(orientation['w'], 0.70711, places=4)
        # the paths the MAP group names must lead to these numbers
        pose = tasks.MAP['pose']
        self.assertEqual((pose['x'], pose['y'], pose['orientation']), ('pose.position.x', 'pose.position.y', 'pose.orientation'))

    def test_the_pose_agent_without_a_robot_in_the_state_is_not_done(self):
        fake = self.serve(reply={'ok': True, 'robot': None})
        self.assertFalse(sim_agent.SimPoseAgent(fake.url).get()['isdone'])

    def test_the_names_are_the_ones_the_map_group_declares(self):
        fake = self.serve()
        node = sim_agent.attach(SimpleNamespace(_ros_node=None), fake.url, ros=False)
        self.assertEqual(sorted(node.agents), sorted([tasks.MAP['sim']['agent'], tasks.MAP['pose']['agent']]))


class AttachTest(unittest.TestCase):
    def test_without_ros_a_stand_in_node_holds_the_agents_and_has_what_robot_agent_asks_of_a_node(self):
        manager = SimpleNamespace(_ros_node=None)
        node = sim_agent.attach(manager, 'http://127.0.0.1:1', ros=False)
        self.assertIs(manager._ros_node, node)
        self.assertEqual(node.cancel_all()['errors'], {})
        self.assertIsNone(node.clear_cancel())
        self.assertTrue(node.no_hardware)
        self.assertEqual(node.agents['sim_command'].conn_type, 'client_service')

    def test_with_ros_the_agents_join_the_nodes_own_and_the_node_stays(self):
        existing = SimpleNamespace(agents={'head_cam': object()})
        manager = SimpleNamespace(_ros_node=existing)
        self.assertIs(sim_agent.attach(manager, 'http://127.0.0.1:1', ros=True), existing)
        self.assertEqual(sorted(existing.agents), ['head_cam', 'sim_command', 'sim_pose'])

    def test_with_ros_but_no_node_nothing_is_made_up(self):
        manager = SimpleNamespace(_ros_node=None)
        self.assertIsNone(sim_agent.attach(manager, 'http://127.0.0.1:1', ros=True))
        self.assertIsNone(manager._ros_node)  # robot_agent makes the real node itself

    def test_a_second_attach_changes_nothing(self):
        manager = SimpleNamespace(_ros_node=None)
        first = sim_agent.attach(manager, 'http://127.0.0.1:1', ros=False)
        self.assertIs(sim_agent.attach(manager, 'http://127.0.0.1:1', ros=False), first)
        self.assertEqual(len(first.agents), 2)

    def test_the_switch_off_leaves_the_manager_as_it_was(self):
        manager = SimpleNamespace(_ros_node=None)
        self.assertIsNone(sim_agent.attach(manager, 'http://127.0.0.1:1', ros=False, enabled=False))
        self.assertIsNone(manager._ros_node)


class LazyManager:
    """What robot_agent's DeviceManager does: `_ros_node` is None until the first `_get_ros_node()` makes the node."""

    def __init__(self, node=None):
        self._ros_node, self.made = node, 0

    def _get_ros_node(self):
        if self._ros_node is None:
            self.made += 1
            self._ros_node = SimpleNamespace(agents={})
        return self._ros_node


def run_attach(manager, **kwargs):
    """attach(...) -> (what it returned, what it printed)."""
    with contextlib.redirect_stdout(io.StringIO()) as out:
        node = sim_agent.attach(manager, LateAttachTest.URL, **kwargs)
    return node, out.getvalue()


class LateAttachTest(unittest.TestCase):
    """With ROS the node is made on the first ROS connection, after serve.py attached: the agents join when it is made."""
    URL = 'http://127.0.0.1:1'
    NAMES = [tasks.SIM_AGENT, tasks.POSE_AGENT]

    def test_with_ros_and_no_node_yet_the_agents_join_the_node_when_it_is_made(self):
        manager = LazyManager()
        self.assertIsNone(run_attach(manager, ros=True)[0])
        self.assertIsNone(manager._ros_node)  # nothing is made up at attach time
        node = manager._get_ros_node()
        self.assertEqual(sorted(node.agents), sorted(self.NAMES))
        self.assertEqual(manager.made, 1)

    def test_a_late_attach_says_so_once_with_the_line_of_an_early_one(self):
        manager = LazyManager()
        run_attach(manager, ros=True)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            manager._get_ros_node()
            manager._get_ros_node()  # the second call says nothing more
        self.assertEqual(out.getvalue().count('Sim bar agents'), 1)
        self.assertIn('sim_command, sim_pose -> %s/sim/command' % self.URL, out.getvalue())

    def test_the_node_is_made_once_and_calling_again_does_not_wrap_or_replace_the_agents(self):
        manager = LazyManager()
        run_attach(manager, ros=True)
        run_attach(manager, ros=True)  # a second attach must not wrap again
        node = manager._get_ros_node()
        first = dict(node.agents)
        self.assertIs(manager._get_ros_node(), node)
        self.assertEqual(manager.made, 1)
        self.assertTrue(all(node.agents[name] is first[name] for name in self.NAMES))

    def test_the_wrapper_does_not_pile_up_when_attach_is_called_again(self):
        manager = LazyManager()
        run_attach(manager, ros=True)
        wrapped = manager._get_ros_node
        run_attach(manager, ros=True)
        self.assertIs(manager._get_ros_node, wrapped)

    def test_a_node_that_is_there_gets_the_agents_at_once_and_nothing_is_wrapped(self):
        node = SimpleNamespace(agents={})
        manager = LazyManager(node)
        self.assertIs(run_attach(manager, ros=True)[0], node)
        self.assertEqual(sorted(node.agents), sorted(self.NAMES))
        self.assertNotIn('_get_ros_node', vars(manager))  # still the class's method, not a wrapper

    def test_a_node_made_between_the_check_and_the_wrap_is_not_missed(self):
        manager = LazyManager()
        real = manager._get_ros_node
        original_setattr = LazyManager.__setattr__

        def make_node_while_wrapping(self, name, value):  # the load thread wins the race just as the wrapper is set
            original_setattr(self, name, value)
            if name == '_get_ros_node' and self._ros_node is None:
                real()

        with mock.patch.object(LazyManager, '__setattr__', make_node_while_wrapping):
            node = run_attach(manager, ros=True)[0]
        self.assertIs(node, manager._ros_node)
        self.assertEqual(sorted(node.agents), sorted(self.NAMES))

    def test_the_switch_off_wraps_and_makes_nothing(self):
        manager = LazyManager()
        self.assertIsNone(run_attach(manager, ros=True, enabled=False)[0])
        self.assertNotIn('_get_ros_node', vars(manager))
        manager._get_ros_node()
        self.assertEqual(manager._ros_node.agents, {})

    def test_without_ros_the_stand_in_node_is_still_made_and_nothing_is_wrapped(self):
        manager = LazyManager()
        node = run_attach(manager, ros=False)[0]
        self.assertIsInstance(node, sim_agent.SimNode)
        self.assertNotIn('_get_ros_node', vars(manager))

    def test_a_node_that_cannot_take_the_agents_still_comes_back_and_the_error_is_said(self):
        manager = LazyManager()
        run_attach(manager, ros=True)
        with mock.patch.object(sim_agent, '_put_agents', side_effect=RuntimeError('boom')), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            node = manager._get_ros_node()
        self.assertIs(node, manager._ros_node)
        self.assertIn('boom', out.getvalue())


class NotAttachedSaysWhyTest(unittest.TestCase):
    def test_the_switch_off_says_so(self):
        self.assertIn('AIWORKER_SIM_BAR', run_attach(LazyManager(), ros=True, enabled=False)[1])

    def test_no_node_yet_says_the_agents_come_when_the_ros_node_is_made(self):
        said = run_attach(LazyManager(), ros=True)[1]
        self.assertIn('not attached yet', said)
        self.assertIn('ROS node is made', said)

    def test_a_manager_that_cannot_be_wrapped_says_so(self):
        said = run_attach(SimpleNamespace(_ros_node=None), ros=True)[1]
        self.assertIn('not attached', said)
        self.assertIn('_get_ros_node', said)


class AttachNeverStopsTheApiTest(unittest.TestCase):
    def test_without_an_agent_state_the_sim_bar_is_skipped_with_a_line_and_no_raise(self):
        import contextlib
        import io
        from unittest import mock

        from aiworker_robot import serve
        for failure in (ImportError('no robot_agent'), RuntimeError('No active AgentState')):
            with mock.patch.object(sim_agent, 'attach', side_effect=failure), contextlib.redirect_stdout(io.StringIO()) as out:
                serve.attach_sim_bar('http://127.0.0.1:1')
            self.assertIn('not attached', out.getvalue())


class ThroughRobotAgentTest(unittest.TestCase):
    """The route the dashboard uses: POST /agent/sim_command/send of a real robot_agent app reaches the scene server."""

    def setUp(self):
        try:
            from fastapi.testclient import TestClient
            from robot_agent.app_factory import create_app
        except ImportError:
            self.skipTest('robot_agent is not importable')
        import tempfile
        from unittest import mock

        from aiworker_robot import serve, site
        self.fake = FakeSceneServer(reply={'ok': True, 'scene': 'workbench_pick_place', 'objects': []})
        self.addCleanup(self.fake.close)
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)  # the app's device thread may still write
        self.addCleanup(folder.cleanup)
        self.enterContext(mock.patch.dict('os.environ', {'ROBOT_AGENT_ROS': 'off'}))  # a simulated robot needs no ROS
        self.enterContext(mock.patch('robot_agent.state._CURRENT', None))  # create_app's process-wide state is put back
        self.enterContext(mock.patch('robot_agent.runtime._BOOTED', False))  # one app per process otherwise: another test made one
        self.enterContext(mock.patch('robot_agent.runtime._BOOT_ROBOT_PKG', None))
        config_dir = site.write_site(folder.name)
        app = create_app('aiworker_robot', config_dir=config_dir, location=site.SITE)
        self.client = TestClient(app, client=('127.0.0.1', 50000))  # robot_agent takes commands from this computer only
        serve.attach_sim_bar(self.fake.url)

    def test_state_and_reset_reach_the_scene_server_and_its_answer_comes_back(self):
        answer = self.client.post('/agent/sim_command/send', json={'cmd': 'state'}).json()
        self.assertTrue(answer['isdone'])
        self.assertEqual(answer['scene'], 'workbench_pick_place')
        self.client.post('/agent/sim_command/send', json={'cmd': 'reset', 'what': 'objects'})
        self.assertEqual(self.fake.bodies, [{'cmd': 'state'}, {'cmd': 'reset', 'what': 'objects'}])

    def test_the_pose_agent_is_read_without_a_send(self):
        self.fake.reply = {'ok': True, 'robot': {'pos': [0.0, 0.0, 1.3], 'yaw_deg': 0.0}}
        value = self.client.get('/agent/sim_pose/get').json()['value']
        self.assertEqual(value['pose']['position']['x'], 0.0)

    def test_an_emergency_stop_keeps_the_dashboard_from_resetting(self):
        from unittest import mock
        with mock.patch('robot_agent.core.estop.latched', return_value=True):  # robot_agent's own latch, not pressed for real
            answer = self.client.post('/agent/sim_command/send', json={'cmd': 'reset', 'what': 'objects'}).json()
        self.assertFalse(answer.get('isdone'))
        self.assertEqual(self.fake.bodies, [])  # refused before it reached the scene server


if __name__ == '__main__':
    unittest.main()
