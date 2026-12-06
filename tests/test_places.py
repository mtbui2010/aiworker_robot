"""The named places of the workbench: declared in configs/tasks.py ENV, the true numbers of the scene file, and place
putting a held object down at a declared place (so that `on <item> -> <place>` can be planned and run)."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import copy
import math
import re
import unittest
from pathlib import Path
from unittest import mock

from fake_arm import HOLD_RAD, FakeArm

from aiworker_robot.configs import sage_namemap, skills_config, tasks
from aiworker_robot.skills import _grasp, _places
from aiworker_robot.skills import pick as pick_module
from aiworker_robot.skills.goto import move_to
from aiworker_robot.skills.pick import place

ROOT = Path(__file__).resolve().parents[1]
SCENE = (ROOT / 'sim' / 'scenes' / 'workbench_pick_place.xml').read_text()
ITEMS = {'pick_cube': [0.68, 0.22, 0.74], 'pick_cylinder': [0.75, 0.08, 0.76], 'pick_block': [0.82, 0.30, 0.77]}
try:
    import robot_agent  # noqa: F401
    HAVE_ROBOT_AGENT = True
except ImportError:  # system python has no robot_agent: those tests skip
    HAVE_ROBOT_AGENT = False


def scene_numbers(name, tag):
    """The three numbers of `pos` and the three of `size` of the geom or body `name` in the scene file."""
    line = next(row for row in SCENE.splitlines() if 'name="%s"' % name in row)
    found = re.search(r'pos="([^"]+)"', line)
    pos = found.group(1).split() if found else ['0', '0', '0']  # no pos = at the origin of its body
    size = re.search(r'size="([^"]+)"', line)
    return [float(v) for v in pos], [float(v) for v in size.group(1).split()] if size else None


def point_of(key):
    entry = tasks.ENV[key]['point']
    return [entry['x'], entry['y'], entry['z']]


class DeclaredPlacesTest(unittest.TestCase):
    def test_the_workbench_declares_the_mat_and_two_bench_spots(self):
        self.assertEqual(sorted(tasks.ENV), ['centre bench spot', 'green mat', 'left bench spot'])

    def test_every_place_says_where_its_numbers_come_from(self):
        for key, entry in tasks.ENV.items():
            sourced = isinstance(entry.get('source'), str) and entry['source'].strip()
            self.assertTrue(sourced or entry.get('assumed') is True, key)
            self.assertFalse(sourced and entry.get('assumed'), '%s is either sourced or assumed' % key)

    def test_every_place_has_what_the_core_reads_and_a_point(self):
        for key, entry in tasks.ENV.items():
            self.assertEqual(set(entry['loc']), {'x', 'y', 'rz'}, key)  # the core reads loc
            self.assertIs(entry['surface'], True, key)  # a support surface things are put down on
            self.assertEqual(set(entry['point']), {'x', 'y', 'z'}, key)
            self.assertTrue(all(math.isfinite(v) for v in point_of(key)), key)

    def test_the_mat_is_where_the_scene_file_puts_it(self):
        (x, y, z), (_, _, half_z) = scene_numbers('target_mat', 'geom')
        self.assertEqual(point_of('green mat'), [x, y, round(z + half_z, 4)])  # its top face

    def test_the_bench_spots_lie_on_the_bench_top_clear_of_the_items(self):
        (bx, by, bz), _ = scene_numbers('workbench', 'body')
        _, (hx, hy, hz) = scene_numbers('bench_top', 'geom')
        top = round(bz + hz, 4)
        for key in ('left bench spot', 'centre bench spot'):
            x, y, z = point_of(key)
            self.assertEqual(z, top, key)
            self.assertLess(abs(x - bx), hx - 0.05, key)  # inside the top, with a margin
            self.assertLess(abs(y - by), hy - 0.05, key)
            for body, (ix, iy, _) in ITEMS.items():  # 0.08 = two objects of 0.03 half width and a finger's room
                self.assertGreater(math.dist((x, y), (ix, iy)), 0.08, '%s too near %s' % (key, body))

    def test_an_item_put_on_a_bench_spot_is_picked_again_with_the_hand_that_put_it_there(self):
        # pick chooses the hand by the sign of y (_grasp.side_of); the items start on the left (y > 0) and the left
        # hand puts them down: at y = 0.00 the second pick took the right hand, which cannot reach the other spot
        for key in ('left bench spot', 'centre bench spot'):
            self.assertEqual(_grasp.side_of(point_of(key)), 'left', key)

    def test_no_place_is_named_like_an_object_the_vision_knows(self):
        names = {name.lower() for key, entry in tasks.ENV.items() for name in [key, *entry.get('aliases', [])]}
        self.assertEqual(names & set(sage_namemap.OBJECTS), set())

    def test_no_name_is_used_for_two_places(self):
        names = [name.lower() for key, entry in tasks.ENV.items() for name in [key, *entry.get('aliases', [])]]
        self.assertEqual(len(names), len(set(names)))

    @unittest.skipUnless(HAVE_ROBOT_AGENT, 'needs robot_agent')
    def test_the_manifest_lists_them(self):
        from robot_agent.api.robot_info import manifest_of
        view = mock.Mock(plan_actions={'Find', 'Pick', 'Place'})
        view.manifest = mock.Mock(robot='aiworker_robot', version='1.0', capabilities={})
        with mock.patch('robot_agent.api.robot_info.pack_keys', return_value={}):
            self.assertEqual(manifest_of(view, tasks.ENV, 'aiworker_sim')['places'], list(tasks.ENV))


class PlanningWithPlacesTest(unittest.TestCase):
    """What the planner and the run guard need besides the names: the places stay in the search, and MoveTo is a skill
    that arrives at a declared place (the guard wants the robot AT the place before a Place; a declared no-op did not
    set that: run r4 on :8264 stopped with "the robot is at None, not at left bench spot")."""

    def test_the_places_stay_in_the_search(self):
        # `search: False` (robot_agent docs/env.md) was tried and made the planner drop the Find and Pick of the first
        # item when the understand step had left another item as `found`: the plan then did not achieve the goal
        for key, entry in tasks.ENV.items():
            self.assertNotIn('search', entry, key)

    def test_moveto_maps_to_the_move_to_skill_not_to_a_no_op(self):
        self.assertEqual(sage_namemap.SKILL_MAP['MoveTo'], 'move_to')
        self.assertEqual(sage_namemap.NOOP_ACTIONS, set())  # a no-op sets no `arrived`: the Place guard refuses
        self.assertIn('MoveTo', sage_namemap.SUPPORTED_ACTIONS)

    def test_the_skill_table_has_it(self):
        self.assertEqual(skills_config.SKILL_CONFIGS['move_to'], ('aiworker_robot.skills.goto', 'move_to'))

    @unittest.skipUnless(HAVE_ROBOT_AGENT, 'needs robot_agent')
    def test_the_adapter_binds_moveto_and_place_with_the_place_name(self):
        from aiworker_robot.configs.adapter import Adapter
        adapter = Adapter()
        self.assertEqual(adapter.bind({'action': 'MoveTo', 'object': 'left bench spot'}),
                         ('move_to', {'inputs': 'left bench spot'}))
        self.assertEqual(adapter.bind({'action': 'Place', 'object': 'left bench spot'}),
                         ('place', {'inputs': 'left bench spot'}))

    @unittest.skipUnless(HAVE_ROBOT_AGENT, 'needs robot_agent')
    def test_the_robot_may_plan_a_moveto_so_the_gate_accepts_it(self):
        from robot_agent.core.planning.robot import RobotView
        self.assertIn('MoveTo', RobotView.load('aiworker_robot').plan_actions)


class MoveToTest(unittest.TestCase):
    """move_to: arrive at a declared place. The robot has no base, so nothing is sent to the robot."""

    def setUp(self):
        # the live ENV (robot_agent's config proxy) gives new dicts at every read: run r6 on :8265 died with
        # StopIteration in move_to, which looked the entry up again by identity; so does the fake here
        patch = mock.patch.object(_places, 'declared', side_effect=lambda: copy.deepcopy(tasks.ENV))
        patch.start()
        self.addCleanup(patch.stop)

    def test_a_declared_place_is_arrived_at_without_moving_anything(self):
        out = move_to(inputs='left bench spot')  # offline_guard: a call to the robot would be refused and fail this
        self.assertTrue(out['isdone'], out)
        self.assertEqual(out['place'], 'left bench spot')
        self.assertEqual(out['point'], point_of('left bench spot'))
        self.assertIn('nothing moved', out['msg'])

    def test_an_alias_and_an_article_name_the_place(self):
        self.assertEqual(move_to(inputs='the mat')['place'], 'green mat')

    def test_an_unknown_place_is_absent(self):
        out = move_to(inputs='shelf')
        self.assertFalse(out['isdone'], out)
        self.assertEqual(out['code'], 'absent')
        self.assertIn('left bench spot', out['msg'])  # it says which places there are

    def test_no_name_is_refused(self):
        self.assertFalse(move_to(inputs=None)['isdone'])
        self.assertFalse(move_to(inputs='  ')['isdone'])


@unittest.skipUnless(HAVE_ROBOT_AGENT, 'needs robot_agent')
class DirectPlansWithMoveToTest(unittest.TestCase):
    """What POST /plan/check says of direct plans on this robot (before: place::<name> was 'unchecked')."""

    def check(self, last_line):
        import tempfile
        from robot_agent.core.planning.plan_check import CheckRobot, check_plan
        from robot_agent.core.planning.robot import RobotView
        from robot_agent.core.skill_registry import SkillRegistry

        from aiworker_robot.configs.skills_config import SKILL_CONFIGS
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        registry = SkillRegistry(folder.name)
        for name in SKILL_CONFIGS:
            registry.register_internal(name, 'no.such.module')  # a check never runs a skill
        robot = CheckRobot(view=RobotView.load('aiworker_robot'), find_skill=registry.get)
        return check_plan('find::cube\npick::cube\n' + last_line, robot)

    def test_the_place_button_with_coordinates_has_no_problem(self):
        self.assertEqual(self.check('place::0.68,0.32,0.74')['problems'], [])

    def test_move_to_then_place_at_a_declared_place_is_judged_ok(self):
        out = self.check('move_to::left bench spot\nplace::left bench spot')
        self.assertEqual((out['problems'], out['places']), ([], ['left bench spot']), out)


class FindPlaceTest(unittest.TestCase):
    def test_a_key_an_alias_and_the_words_around_them_name_a_place(self):
        env = {'green mat': {'aliases': ['Mat'], 'point': {'x': 1, 'y': 2, 'z': 3}}}
        for said in ('green mat', 'Green Mat', ' the green mat ', 'mat', 'the Mat'):
            self.assertIs(_places.find(said, env), env['green mat'], said)

    def test_an_unknown_name_and_an_entry_without_a_point_are_not_places(self):
        env = {'shelf': {'loc': {'x': 0, 'y': 0, 'rz': 0}}}
        self.assertIsNone(_places.find('cube', env))
        self.assertIsNone(_places.find('shelf', env))
        self.assertIsNone(_places.find('cube', {}))

    def test_a_robot_agent_without_the_group_declares_no_places(self):  # found by test_find_vision, which fakes the module
        fake = mock.Mock(spec=['FIND_CONFIGS'])
        with mock.patch.dict('sys.modules', {'robot_agent.skill_configs': fake}), \
                mock.patch.object(__import__('robot_agent'), 'skill_configs', fake, create=True):
            self.assertEqual(_places.declared(), {})

    def test_a_bad_point_is_an_error_not_a_guess(self):
        env = {'spot': {'point': {'x': 1, 'y': 'far', 'z': 0.7}}}
        with self.assertRaises(ValueError):
            _places.find('spot', env)


class PlaceAtDeclaredPlaceTest(unittest.TestCase):
    def setUp(self):
        self.robot = FakeArm(ITEMS).install(self)
        self.robot.gripper['left'] = HOLD_RAD  # the left arm holds something
        patch = mock.patch.object(_places, 'declared', return_value=tasks.ENV)
        patch.start()
        self.addCleanup(patch.stop)

    def poses(self):
        return [c[2] for c in self.robot.motions if c[0] == 'movel']

    def test_a_held_cube_is_put_down_on_the_surface_of_the_place(self):
        out = place(inputs='cube>>left bench spot')
        self.assertTrue(out['isdone'], out)
        x, y, top = point_of('left bench spot')
        # the cube's centre ends 0.02 over the surface; the tool point is that, plus the 0.01 clearance, behind-pad shift on x
        self.assertEqual(self.poses()[1][:3], (round(x + 0.012 * math.sin(math.radians(45)), 4), y, round(top + 0.02 + 0.01, 4)))
        self.assertEqual(out['target'], [x, y, round(top + 0.02, 4)])  # where the centre of the cube went

    def test_the_height_follows_the_held_object(self):
        self.assertTrue(place(inputs='cylinder>>centre bench spot')['isdone'])
        _, _, top = point_of('centre bench spot')
        # a cylinder half 0.04 high, grasp offset 0.005 (its top 0.04 less the finger depth 0.035): centre + offset + clearance
        self.assertEqual(self.poses()[1][2], round(top + 0.04 + 0.005 + 0.01, 4))

    def test_it_remembers_what_pick_took(self):
        pick_module._held['left'] = 'pick_cylinder'
        place(inputs='centre bench spot')
        _, _, top = point_of('centre bench spot')
        self.assertEqual(self.poses()[1][2], round(top + 0.04 + 0.005 + 0.01, 4))

    def test_the_place_is_named_without_the_object_too(self):
        out = place(inputs='the left bench spot')
        self.assertTrue(out['isdone'], out)

    def test_the_hand_goes_above_the_place_before_going_down(self):
        place(inputs='cube>>left bench spot')
        above, down = self.poses()[:2]  # the third is the way up again
        self.assertAlmostEqual(above[2] - down[2], 0.10)  # approach
        self.assertEqual(above[:2], down[:2])

    def test_an_unreachable_place_moves_nothing_and_keeps_the_object(self):
        self.robot.fail = lambda c: 'IK: unreachable' if c[0] == 'movel' else None
        out = place(inputs='cube>>green mat')
        self.assertFalse(out['isdone'], out)
        self.assertIn('holding', out['msg'])
        self.assertNotIn(('grip', 'left', 'open'), self.robot.calls)

    def test_an_object_name_still_means_on_top_of_that_object(self):
        out = place(inputs='cube>>cylinder')
        self.assertTrue(out['isdone'], out)
        self.assertEqual(self.poses()[1][:2], (0.7585, 0.08))

    def test_an_unknown_name_is_still_not_found(self):
        out = place(inputs='cube>>shelf')
        self.assertFalse(out['isdone'], out)
        self.assertIn('not found', out['msg'])


if __name__ == '__main__':
    unittest.main()
