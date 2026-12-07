"""The Sim bar's `sim_command` of the AI Worker's sim (docs/sim_bar.md): state, reset, the refusals, the HTTP route.

Fake scene and fake driver (no MuJoCo): the commands are decided in aiworker_robot/sim_command.py.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import json
import sys
import unittest
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helper next to the tests, also under -m unittest
from body_needed import needs_body  # noqa: E402

from aiworker_robot.sim_command import CAPS, SimCommands  # noqa: E402

START = {'pick_cube': (0.68, 0.22, 0.76), 'pick_cylinder': (0.75, 0.08, 0.76), 'pick_block': (0.82, 0.30, 0.77)}


class FakeScene:
    """A driver's object side: bodies with a start pose, a current pose and a clock that a full reset must keep."""

    def __init__(self):
        self.pos = {name: list(at) for name, at in START.items()}
        self.time, self.robot_at_home, self.calls = 5.0, False, []

    def object_poses(self):
        return [{'body': name, 'pos': list(self.pos[name]), 'quat': [1.0, 0.0, 0.0, 0.0],
                 'start_pos': list(START[name]), 'start_quat': [1.0, 0.0, 0.0, 0.0]} for name in self.pos]

    def restore_objects(self):
        self.calls.append('restore_objects')
        self.pos = {name: list(at) for name, at in START.items()}
        return sorted(self.pos)

    def restore_all(self):
        self.calls.append('restore_all')
        self.pos = {name: list(at) for name, at in START.items()}
        self.robot_at_home = True

    def robot_pose(self):
        return {'pos': [0.0, 0.0, 0.0], 'yaw_deg': 0.0}


class StubApi:
    """What SimCommands asks of the robot API: the parts a running command uses and the e-stop latch."""

    def __init__(self, busy=(), estopped=False):
        self.busy, self.estopped = set(busy), estopped

    def busy_parts(self):
        return set(self.busy)

    def health(self):
        return {'estopped': self.estopped}


def commands(busy=(), estopped=False, spots=('green mat',)):
    scene = FakeScene()
    return SimCommands(StubApi(busy, estopped), scene, 'workbench_pick_place', spots), scene


class StateTest(unittest.TestCase):
    def test_state_has_the_keys_the_sim_bar_reads(self):
        sim, _ = commands()
        state = sim.handle({'cmd': 'state'})
        self.assertTrue(state['ok'])
        self.assertEqual(state['scene'], 'workbench_pick_place')
        self.assertEqual((state['scene_def'], state['scenes'], state['furniture'], state['catalog']), ({}, [], {}, {}))
        self.assertEqual(state['spots'], ['green mat'])
        self.assertFalse(state['dirty'])
        json.dumps(state)  # plain data: it travels as JSON

    def test_state_says_what_this_sim_cannot_do(self):
        sim, _ = commands()
        self.assertEqual(sim.handle({'cmd': 'state'})['caps'],
                         {'drawers': False, 'furniture': False, 'scenes': False, 'edit_objects': False})
        self.assertEqual(CAPS, sim.handle({'cmd': 'state'})['caps'])

    def test_every_object_is_listed_with_body_name_and_world_position(self):
        sim, _ = commands()
        objects = {o['body']: o for o in sim.handle({'cmd': 'state'})['objects']}
        self.assertEqual(sorted(objects), sorted(START))
        cube = objects['pick_cube']
        self.assertEqual((cube['name'], cube['pos'], cube['ycb'], cube['surface'], cube['moved']),
                         ('cube', [0.68, 0.22, 0.76], None, None, False))
        self.assertEqual(len(cube['quat']), 4)
        self.assertIn('yaw_deg', cube)

    def test_a_moved_object_shows_as_moved_and_the_scene_as_dirty(self):
        sim, scene = commands()
        scene.pos['pick_cube'] = [0.5, 0.0, 0.76]
        state = sim.handle({'cmd': 'state'})
        self.assertTrue(state['dirty'])
        moved = {o['body']: o['moved'] for o in state['objects']}
        self.assertEqual(moved, {'pick_cube': True, 'pick_cylinder': False, 'pick_block': False})

    def test_an_item_that_only_settled_onto_its_support_is_not_moved_but_a_lifted_one_is(self):
        sim, scene = commands()
        scene.pos['pick_cube'][2] -= 0.02  # the cube starts 2 cm above the bench (scene file) and falls onto it
        self.assertFalse(sim.handle({'cmd': 'state'})['dirty'])
        scene.pos['pick_cube'][2] += 0.02 + 0.05  # carried 5 cm up
        self.assertTrue(sim.handle({'cmd': 'state'})['dirty'])

    def test_an_item_pushed_a_centimetre_along_the_bench_is_moved(self):
        sim, scene = commands()
        scene.pos['pick_block'][0] += 0.01
        self.assertTrue(sim.handle({'cmd': 'state'})['dirty'])

    def test_the_robot_stands_where_the_model_puts_it(self):
        sim, _ = commands()
        self.assertEqual(sim.handle({'cmd': 'state'})['robot'], {'pos': [0.0, 0.0, 0.0], 'yaw_deg': 0.0})


class ResetTest(unittest.TestCase):
    def moved(self, scene):
        scene.pos['pick_cube'] = [0.5, 0.1, 0.9]
        scene.pos['pick_block'] = [0.9, -0.2, 0.77]

    def test_reset_objects_puts_every_object_back_at_its_start(self):
        sim, scene = commands()
        self.moved(scene)
        answer = sim.handle({'cmd': 'reset', 'what': 'objects'})
        self.assertTrue(answer['ok'], answer)
        self.assertEqual(scene.pos, {name: list(at) for name, at in START.items()})
        self.assertFalse(sim.handle({'cmd': 'state'})['dirty'])
        self.assertFalse(scene.robot_at_home)  # objects only: the robot is not touched

    def test_reset_scene_is_reset_objects_there_are_no_drawers(self):
        sim, scene = commands()
        self.moved(scene)
        self.assertTrue(sim.handle({'cmd': 'reset', 'what': 'scene'})['ok'])
        self.assertEqual(scene.calls, ['restore_objects'])

    def test_reset_all_also_takes_the_robot_home(self):
        sim, scene = commands()
        self.moved(scene)
        self.assertTrue(sim.handle({'cmd': 'reset', 'what': 'all'})['ok'])
        self.assertEqual(scene.calls, ['restore_all'])
        self.assertTrue(scene.robot_at_home)
        self.assertEqual(scene.pos['pick_cube'], list(START['pick_cube']))

    def test_reset_without_what_is_reset_objects(self):
        sim, scene = commands()
        self.moved(scene)
        self.assertTrue(sim.handle({'cmd': 'reset'})['ok'])
        self.assertEqual(scene.calls, ['restore_objects'])

    def test_an_unknown_what_is_refused_and_nothing_moves(self):
        sim, scene = commands()
        answer = sim.handle({'cmd': 'reset', 'what': 'drawers'})
        self.assertFalse(answer['ok'])
        self.assertIn('drawers', answer['msg'])
        self.assertEqual(scene.calls, [])

    def test_a_running_motion_refuses_every_reset_and_nothing_moves(self):
        sim, scene = commands(busy={'joint:arm_l_joint1'})
        self.moved(scene)
        for what in ('objects', 'scene', 'all'):
            answer = sim.handle({'cmd': 'reset', 'what': what})
            self.assertFalse(answer['ok'], what)
            self.assertIn('motion is running', answer['msg'])
        self.assertEqual(scene.calls, [])
        self.assertEqual(scene.pos['pick_cube'], [0.5, 0.1, 0.9])

    def test_a_latched_estop_refuses_every_reset_and_nothing_moves(self):
        sim, scene = commands(estopped=True)
        for what in ('objects', 'scene', 'all'):
            answer = sim.handle({'cmd': 'reset', 'what': what})
            self.assertFalse(answer['ok'], what)
            self.assertIn('emergency stop', answer['msg'])
        self.assertEqual(scene.calls, [])

    def test_state_is_still_answered_during_a_motion_and_an_estop(self):
        sim, _ = commands(busy={'base'}, estopped=True)
        self.assertTrue(sim.handle({'cmd': 'state'})['ok'])


class UnsupportedTest(unittest.TestCase):
    def test_the_commands_of_the_later_phases_are_refused_by_name(self):
        sim, scene = commands()
        for name in ('load', 'save', 'delete', 'apply', 'move_object', 'dance'):
            answer = sim.handle({'cmd': name})
            self.assertEqual(answer, {'ok': False, 'msg': f'unsupported: {name} (G2/G3 not implemented)'})
        self.assertEqual(scene.calls, [])

    def test_a_message_without_cmd_is_refused(self):
        sim, _ = commands()
        self.assertFalse(sim.handle({})['ok'])
        self.assertFalse(sim.handle({'cmd': None})['ok'])

    def test_a_driver_that_cannot_restore_says_so(self):
        sim = SimCommands(StubApi(), object(), 'workbench_pick_place', ())
        answer = sim.handle({'cmd': 'reset', 'what': 'objects'})
        self.assertFalse(answer['ok'])
        self.assertIn('cannot', answer['msg'])
        self.assertEqual(sim.handle({'cmd': 'state'})['objects'], [])  # no objects to list, no crash


class SceneServerWiringTest(unittest.TestCase):
    """sim/scripts/scene_server.py gives the service its SimCommands only for a robot that can be commanded."""

    def server(self, motion, scene):
        import importlib.util
        root = Path(__file__).resolve().parents[1]
        sys.path.insert(0, str(root))
        spec = importlib.util.spec_from_file_location('scene_server_simbar_test', root / 'sim' / 'scripts' / 'scene_server.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.MOTION, module.SCENE = motion, scene
        return module

    def test_without_motion_there_is_no_sim_command(self):
        self.assertIsNone(self.server(False, 'workbench_pick_place').sim_commands(StubApi(), FakeScene()))

    def test_the_workbench_lists_its_places_and_another_scene_none(self):
        bench = self.server(True, 'workbench_pick_place').sim_commands(StubApi(), FakeScene())
        self.assertEqual(bench.state()['spots'], ['green mat', 'left bench spot', 'centre bench spot'])
        other = self.server(True, 'bin_sorting').sim_commands(StubApi(), FakeScene())
        self.assertEqual((other.state()['scene'], other.state()['spots']), ('bin_sorting', []))


@needs_body
class RealApiTest(unittest.TestCase):
    """The latch of the real API (robot_body, over its fake driver) is what the refusal reads."""

    def setUp(self):
        from robot_body.unified.api import RobotAPI
        from robot_body.unified.declaration import load_declaration
        from robot_body.unified.fake import FakeDriver
        root = Path(__file__).resolve().parents[1]
        declaration = load_declaration(root / 'robot.yaml', 'ffw_bg2', 'mujoco')
        self.api = RobotAPI(declaration, FakeDriver(declaration))
        self.addCleanup(self.api.close)
        self.scene = FakeScene()
        self.sim = SimCommands(self.api, self.scene, 'workbench_pick_place', ())

    def test_reset_works_when_idle_and_is_refused_after_the_estop_until_it_is_cleared(self):
        self.assertTrue(self.sim.handle({'cmd': 'reset', 'what': 'objects'})['ok'])
        self.api.estop()
        self.assertFalse(self.sim.handle({'cmd': 'reset', 'what': 'objects'})['ok'])
        self.api.clear_estop()
        self.assertTrue(self.sim.handle({'cmd': 'reset', 'what': 'objects'})['ok'])

    def test_the_route_of_the_scene_server_answers_state_and_reset_as_json(self):
        from aiworker_robot.service import AiworkerService
        service = AiworkerService(self.api, world=None, motion=None, sim=self.sim)
        service.start()
        self.addCleanup(service.close)
        self.scene.pos['pick_cube'] = [0.1, 0.1, 0.1]

        def post(body):
            request = urllib.request.Request('http://127.0.0.1:%d/sim/command' % service.port,
                                             data=json.dumps(body).encode(),
                                             headers={'Content-Type': 'application/json'})
            with urllib.request.urlopen(request, timeout=10) as reply:
                return json.loads(reply.read())

        self.assertTrue(post({'cmd': 'state'})['dirty'])
        self.assertTrue(post({'cmd': 'reset', 'what': 'objects'})['ok'])
        self.assertFalse(post({'cmd': 'state'})['dirty'])
        self.assertFalse(post({'cmd': 'save'})['ok'])


if __name__ == '__main__':
    unittest.main()
