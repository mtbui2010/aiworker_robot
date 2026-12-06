"""The named places of the workbench: declared in configs/tasks.py ENV, the true numbers of the scene file, and place
putting a held object down at a declared place (so that `on <item> -> <place>` can be planned and run)."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import math
import re
import unittest
from pathlib import Path
from unittest import mock

from fake_arm import HOLD_RAD, FakeArm

from aiworker_robot.configs import sage_namemap, tasks
from aiworker_robot.skills import _places
from aiworker_robot.skills import pick as pick_module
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
