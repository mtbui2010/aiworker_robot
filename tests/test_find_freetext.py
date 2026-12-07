"""find with free-text names like kcare_robot's find: any text goes to the detector, a name of the table is an alias,
several matches are told apart by score and distance, and pick works from what was measured.

Owner decisions of 2026-12-07 (branch find-kcare-like): free text, 'a,b@place|N', views, once, selection rule, pick.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import math
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_find_vision as base  # noqa: E402  (a module, so that its cases are not collected twice)
from fake_arm import HOLD_RAD  # noqa: E402
from fake_detector import seen  # noqa: E402
from test_find_identity import BLOCK, CUBE, RED_CYLINDER, coloured_shot  # noqa: E402
from test_locate3d import box_around, top  # noqa: E402

from aiworker_robot.configs import sage_namemap, tasks  # noqa: E402
from aiworker_robot.skills import _grasp, _select, _vision  # noqa: E402
from aiworker_robot.skills import find as find_module  # noqa: E402
from aiworker_robot.skills import pick as pick_module  # noqa: E402
from aiworker_robot.skills.find import find  # noqa: E402
from aiworker_robot.skills.pick import pick, place  # noqa: E402

MUG = top(0.50, 0.12, 0.785, 0.05, 0.08)  # 5 x 8 cm top, 6.5 cm high: no declared object looks like it
BOARD = (0.30, 0.70, -0.30, 0.30, 0.74)   # a 40 x 60 cm top, 2 cm high: a surface, not a thing


class FreeCase(base.VisionCase):
    """VisionCase with a picture of what the test puts on the table (default: a mug)."""

    def setUp(self):
        super().setUp()
        self.shot = coloured_shot([(MUG, 'red')])
        self.boxes = {}

    def asked(self):
        """The words of every detector request, as 'a. b.' texts."""
        return [call['prompt'] for call in self.detector.calls]


class ParseTest(unittest.TestCase):
    def test_names_place_and_runs_follow_kcare_robots_syntax(self):
        self.assertEqual(find_module._parse('red cube, blue box'), (['red cube', 'blue box'], None, 1))
        self.assertEqual(find_module._parse('cup,bottle@green mat|3'), (['cup', 'bottle'], 'green mat', 3))
        self.assertEqual(find_module._parse('yellow|2'), (['yellow'], None, 2))
        self.assertEqual(find_module._parse(['cube', 'yellow']), (['cube', 'yellow'], None, 1))  # a plan gives a list
        self.assertEqual(find_module._parse('cup@'), (['cup'], None, 1))

    def test_a_bad_run_count_is_refused_not_guessed(self):
        for text in ('cup|x', 'cup|0', 'cup|11'):
            with self.assertRaises(_vision.VisionError, msg=text):
                find_module._parse(text)

    def test_views_are_a_list_or_text_with_semicolons(self):
        self.assertEqual(find_module._views(None), [None])
        self.assertEqual(find_module._views('down;down,left'), ['down', 'down,left'])
        self.assertEqual(find_module._views(['down', 20]), ['down', 20])


class AliasTest(FreeCase):
    """The name table stays as aliases: existing plans keep working."""

    def test_the_table_is_declared_as_aliases_with_words_and_grasp_keys(self):
        self.assertEqual(sorted(sage_namemap.OBJECTS), ['block', 'blue box', 'cube', 'cylinder', 'red cylinder'])
        self.assertEqual(_vision.resolve(['cube', 'pick_block'])['pick_block'], {'words': 'yellow block',
                                                                                  'body': 'pick_block'})

    def test_the_words_of_an_alias_are_the_alias_too(self):
        self.shot = coloured_shot([(CUBE, 'red')])
        self.boxes = {'red cube': [(box_around(CUBE), 0.8)]}
        entry = find(inputs='red cube')['ins']['red cube']
        self.assertEqual(entry['body'], 'pick_cube')
        self.assertNotIn('facts', entry)  # the declared facts, as for the alias

    def test_an_alias_alone_asks_every_table_word_as_before(self):
        find(inputs='cube')
        self.assertEqual(self.asked(), [base.ALL_WORDS])


class FreeTextTest(FreeCase):
    def test_a_bare_word_reaches_the_detector_as_text(self):
        self.shot = coloured_shot([(BLOCK, 'yellow')])
        self.boxes = {'yellow': [(box_around(BLOCK), 0.7)]}
        out = find(inputs='yellow')
        self.assertTrue(out['isdone'], out)
        self.assertEqual(self.asked(), ['yellow.'])  # the free word only: no alias words
        entry = out['ins']['yellow']
        self.assertEqual(entry['body'], 'pick_block')  # it fits the declared block: its facts are used
        for got, want in zip(entry['loc_3d'], [0.50, 0.055, 0.77]):
            self.assertAlmostEqual(got, want, delta=0.006)
        self.no_truth_and_no_motion()

    def test_a_comma_list_of_free_texts_is_one_request(self):
        self.boxes = {'mug': [(box_around(MUG), 0.8)]}
        out = find(inputs='mug, banana')
        self.assertEqual(self.asked(), ['mug. banana.'])
        self.assertEqual((out['isdone'], list(out['ins'])), (False, ['mug']))
        self.assertIn('banana not found', out['msg'])

    def test_an_alias_and_a_free_text_are_asked_together(self):
        side = top(0.53, 0.06, 0.785, 0.05, 0.08)  # beside the cube: the picture is only 18 cm wide
        self.shot = coloured_shot([(CUBE, 'red'), (side, 'red')])
        self.boxes = {'red cube': [(box_around(CUBE), 0.8)], 'mug': [(box_around(side), 0.8)]}
        out = find(inputs='cube, mug')
        self.assertTrue(out['isdone'], out)
        self.assertEqual(self.asked(), [base.ALL_WORDS + ' mug.'])

    def test_a_thing_that_fits_no_declared_object_is_measured(self):
        self.boxes = {'mug': [(box_around(MUG), 0.8)]}
        entry = find(inputs='mug')['ins']['mug']
        self.assertIsNone(entry['body'])
        facts = entry['facts']
        self.assertTrue(facts['measured'])
        for key, want in (('width_m', 0.08), ('depth_m', 0.05), ('top_m', 0.0325), ('bottom_m', 0.0325)):
            self.assertAlmostEqual(facts[key], want, delta=0.006, msg=key)
        for got, want in zip(entry['loc_3d'], [0.50, 0.12, 0.7525]):  # half its height under the top face
            self.assertAlmostEqual(got, want, delta=0.006)

    def test_a_banana_is_asked_for_not_refused(self):
        out = find(inputs='banana')  # the old answer was "unknown object banana" before any picture
        self.assertEqual((out['isdone'], out['code']), (False, 'absent'), out)
        self.assertEqual((self.asked(), len(self.shots), len(self.tilts)), (['banana.'], 1, 1))

    def test_a_box_on_a_surface_wider_than_a_thing_is_refused_with_the_reason(self):
        self.shot = coloured_shot([(BOARD, 'red')])
        self.boxes = {'board': [(box_around(BOARD), 0.9)]}
        out = find(inputs='board')
        self.assertEqual((out['isdone'], out['ins']), (False, {}))
        self.assertIn('board not found', out['msg'])

    def test_a_box_of_bare_table_has_no_object_and_says_so(self):
        self.boxes = {'mug': [([0, 0, 30, 30], 0.9)]}
        out = find(inputs='mug')
        self.assertEqual((out['isdone'], out['ins']), (False, {}))
        self.assertIn('surface', out['msg'])

    def test_a_low_score_is_not_a_thing(self):
        self.boxes = {'mug': [(box_around(MUG), 0.2)]}  # under box_threshold 0.35
        self.assertFalse(find(inputs='mug')['isdone'])

    def test_a_label_that_holds_the_word_counts(self):
        # the detector answered with its own longer label for the thing: 'red' is in 'red mug'
        self.detector.answer = lambda words, image: [seen('red mug', box_around(MUG), 0.8)]
        self.assertTrue(find(inputs='red')['isdone'])


class SeveralMatchesTest(FreeCase):
    """'red' matches the cube and the red cylinder: the best by score AND distance, kcare_robot's selector."""

    def setUp(self):
        super().setUp()
        self.shot = coloured_shot([(CUBE, 'red'), (RED_CYLINDER, 'red')])

    def say(self, cube_score, cylinder_score, **select):
        self.boxes = {'red': [(box_around(CUBE), cube_score), (box_around(RED_CYLINDER), cylinder_score)]}
        self.detector.thresholds['select'] = select

    def taken(self):
        out = find(inputs='red')
        self.assertTrue(out['isdone'], out)
        return out['ins']['red']

    def test_without_a_declared_rule_the_most_confident_one_is_taken(self):
        self.say(0.5, 0.7)
        self.assertEqual(self.taken()['body'], 'pick_red_cyl_1')

    def test_the_distance_to_the_target_can_beat_a_higher_score(self):
        # the camera is 0.7625 m from the cube and 0.7439 m from the cylinder (centres); the target is the cube's
        self.say(0.5, 0.7, weight={'quality': 0.5, 'distance': 0.5}, target_distance=0.7625, distance_sigma=0.01)
        entry = self.taken()
        self.assertEqual((entry['body'], entry['count']), ('pick_cube', 2))

    def test_with_the_target_at_the_other_one_it_is_taken_instead(self):
        self.say(0.7, 0.5, weight={'quality': 0.5, 'distance': 0.5}, target_distance=0.7439, distance_sigma=0.01)
        self.assertEqual(self.taken()['body'], 'pick_red_cyl_1')

    def test_the_declared_numbers_are_kcare_robots_profile_and_say_they_are_assumed(self):
        select = tasks.FIND_CONFIGS['select']
        self.assertEqual((select['weight'], select['target_distance'], select['distance_sigma'], select['near_point']),
                         ({'quality': 0.8, 'distance': 0.1, 'near': 0.1}, 0.9, 0.01, 'center'))
        self.assertIs(select['assumed'], True)
        self.assertIs(tasks.FIND_CONFIGS['free_text']['assumed'], True)

    def test_the_message_says_how_it_was_chosen(self):
        self.say(0.5, 0.7)
        self.assertIn('2 seen, the best by score and distance taken', find(inputs='red')['msg'])

    def test_an_alias_still_takes_the_most_confident_one_by_score_alone(self):
        # two cubes seen; the rule would take the left one (its distance is the target), the alias the better score
        self.shot = coloured_shot([(base.LEFT, 'red'), (base.RIGHT, 'red')])
        self.boxes = {'red cube': [(box_around(base.LEFT), 0.5), (box_around(base.RIGHT), 0.8)]}
        self.detector.thresholds['select'] = {'weight': {'quality': 0.1, 'distance': 0.9},
                                              'target_distance': 0.7625, 'distance_sigma': 0.01}
        out = find(inputs='cube')
        self.assertAlmostEqual(out['ins']['cube']['loc_3d'][0], 0.54, delta=0.003)
        self.assertIn('2 seen, the most confident one taken', out['msg'])


class SelectRuleTest(unittest.TestCase):
    """_select.choose is visionserve's select_target_object with the composite weights."""

    SELECT = {'weight': {'quality': 0.8, 'distance': 0.1, 'near': 0.1}, 'target_distance': 0.9,
              'distance_sigma': 0.2, 'near_point': 'center'}

    def candidates(self):
        return [{'score': 0.6, 'distance': 0.95, 'pixel': (100, 100)},
                {'score': 0.7, 'distance': 1.60, 'pixel': (10, 10)},
                {'score': 0.65, 'distance': 0.90, 'pixel': (150, 90)}]

    def test_the_numbers_are_the_composite_of_the_three_criteria(self):
        one = self.candidates()
        near = [1.0 - math.hypot(c['pixel'][0] - 100, c['pixel'][1] - 100) / math.hypot(90, 90) for c in one]
        totals = [0.8 * c['score'] + 0.1 * math.exp(-0.5 * ((c['distance'] - 0.9) / 0.2) ** 2) + 0.1 * n
                  for c, n in zip(one, near)]
        self.assertEqual(_select.choose(one, self.SELECT, (200, 200)), totals.index(max(totals)))

    def test_it_agrees_with_visionserve_where_that_is_installed(self):
        try:
            import numpy
            from visionserve.postprocess import select_target_object
        except ImportError:
            self.skipTest('needs visionserve and numpy')
        one = self.candidates()
        boxes = [[c['pixel'][0] - 5, c['pixel'][1] - 5, 10, 10] for c in one]  # x, y, w, h as on the wire
        depth = numpy.zeros((200, 200), dtype='float32')
        result = mock.Mock(masks=[])
        result.detections = [types.SimpleNamespace(bbox=box, conf=c['score'], cls='red') for box, c in zip(boxes, one)]
        intrinsics = [1000.0, 1000.0, 100.0, 100.0]
        for c, box in zip(one, boxes):  # a depth at which the camera distance of the box centre is c['distance']
            u, v = box[0] + 5, box[1] + 5
            ray = math.sqrt(1 + ((u - 100) / 1000) ** 2 + ((v - 100) / 1000) ** 2)
            depth[int(box[1]):int(box[1]) + 10, int(box[0]):int(box[0]) + 10] = c['distance'] / ray
        _, theirs = select_target_object(
            result, cls='red', image_size=(200, 200), depth_result=depth, intrinsics=intrinsics,
            near_point='center', target_distance=0.9, distance_sigma=0.2, return_index=True,
            weights={'conf': 0.8, 'distance': 0.1, 'near': 0.1})
        self.assertEqual(_select.choose(one, self.SELECT, (200, 200)), theirs)

    def test_a_criterion_without_its_number_does_not_count(self):
        one = self.candidates()
        no_target = dict(self.SELECT, target_distance=None, near_point=None)
        self.assertEqual(_select.choose(one, no_target, (200, 200)), 1)  # the score alone: 0.7

    def test_nothing_declared_takes_the_best_score_and_the_first_of_equals(self):
        one = self.candidates()
        self.assertEqual(_select.choose(one, {}, (200, 200)), 1)
        self.assertEqual(_select.choose([dict(c, score=0.5) for c in one], None, (200, 200)), 0)

    def test_no_depth_scores_zero_for_distance_but_its_weight_stays(self):
        one = [{'score': 0.5, 'distance': None, 'pixel': (100, 100)}, {'score': 0.5, 'distance': 0.9, 'pixel': (100, 100)}]
        self.assertEqual(_select.choose(one, self.SELECT, (200, 200)), 1)


class SearchTest(FreeCase):
    """Retries like kcare_robot's find: runs 'names|N', views, '@place' and once."""

    def setUp(self):
        super().setUp()
        # ENV comes from the declared places, as the running agent has it
        import robot_agent.skill_configs as configs  # the fake module of this test
        configs.ENV = tasks.ENV
        self.mug_from = 99  # the picture number from which the mug is seen
        self.detector.answer = self.answer

    def answer(self, words, image):
        seen_now = len(self.shots) >= self.mug_from
        return [seen('mug', box_around(MUG), 0.8)] if words == 'mug' and seen_now else []

    def test_the_default_is_one_look_from_the_declared_head_position(self):
        out = find(inputs='mug')
        self.assertEqual((out['isdone'], self.tilts, len(self.shots)), (False, [35], 1))

    def test_each_view_in_turn_until_it_finds(self):
        self.mug_from = 2
        out = find(inputs='mug', views='down;down,left;up')
        self.assertTrue(out['isdone'], out)
        self.assertEqual(self.tilts, ['down', 'down,left'])  # the second view found it: no third

    def test_every_view_is_tried_when_nothing_is_found(self):
        find(inputs='mug', views=['down', 'down,left', 20])
        self.assertEqual(self.tilts, ['down', 'down,left', 20])

    def test_look_down_false_keeps_the_head_still_whatever_the_views(self):
        find(inputs='mug', views='down', look_down=False)
        self.assertEqual((self.tilts, len(self.shots)), ([], 1))

    def test_runs_repeat_the_whole_view_list(self):
        out = find(inputs='mug|3', views='down;straight')
        self.assertEqual((out['isdone'], len(self.shots), self.tilts), (False, 3 * 2, ['down', 'straight'] * 3))

    def test_a_later_run_that_finds_ends_the_search(self):
        self.mug_from = 3
        self.assertTrue(find(inputs='mug|5')['isdone'])
        self.assertEqual(len(self.shots), 3)

    def test_once_is_the_default_and_walks_no_place(self):
        find(inputs='mug')
        self.assertEqual(len(self.shots), 1)

    def test_once_false_tries_every_place_of_the_site_after_the_first_fails(self):
        out = find(inputs='mug', once=False)
        self.assertEqual((out['isdone'], len(self.shots)), (False, 1 + 3))  # here, then the three places of ENV
        self.assertIn('also looked at green mat, left bench spot, centre bench spot', out['msg'])

    def test_once_false_stops_at_the_place_that_finds(self):
        self.mug_from = 3
        self.assertTrue(find(inputs='mug', once='false')['isdone'])
        self.assertEqual(len(self.shots), 3)

    def test_once_false_with_a_find_at_the_first_look_walks_nothing(self):
        self.mug_from = 1
        self.assertTrue(find(inputs='mug', once=False)['isdone'])
        self.assertEqual(len(self.shots), 1)

    def test_a_place_of_the_site_is_arrived_at_before_looking(self):
        self.mug_from = 1
        out = find(inputs='mug@left bench spot')
        self.assertTrue(out['isdone'], out)
        self.assertEqual(len(self.shots), 1)

    def test_a_place_the_site_does_not_have_fails_before_any_picture(self):
        out = find(inputs='mug@the moon')
        self.assertEqual((out['isdone'], out['code']), (False, 'absent'), out)
        self.assertIn('not a place of this site', out['msg'])
        self.assertEqual((self.shots, self.tilts), ([], []))

    def test_a_bad_once_is_a_software_error_not_a_guess(self):
        out = find(inputs='mug', once='maybe')
        self.assertEqual((out['isdone'], out['code']), (False, 'software'), out)

    def test_a_stopped_run_ends_the_search_at_once(self):
        with mock.patch.object(find_module._vision, 'cancel_requested', lambda: True):
            out = find(inputs='mug|5', once=False)
        self.assertEqual((out['code'], self.shots), ('cancelled', []))

    def test_the_truth_answer_of_a_bare_script_ignores_all_of_it(self):
        self.detector.running = False  # no agent runs in this process
        out = find(inputs='cube@left bench spot|2', views='down', once=False)
        self.assertEqual((out['ins']['cube']['source'], self.tilts, self.shots), ('sim_ground_truth', [], []))


class PickFreeTextTest(FreeCase):
    """pick of an object that has no table entry: the grasp comes from the measured facts."""

    def setUp(self):
        super().setUp()
        self.boxes = {'mug': [(box_around(MUG), 0.8)]}
        patcher = mock.patch.object(pick_module, 'time')  # no real wait for the hold check
        patcher.start()
        self.addCleanup(patcher.stop)

    def heights(self):
        return [c[2][2] for c in self.robot.motions if c[0] == 'movel']

    def test_a_mug_is_picked_by_its_measured_top(self):
        out = pick(inputs='mug')
        self.assertTrue(out['isdone'], out)
        self.assertEqual(out['object'], 'mug')
        top_z = 0.785  # the tool point goes finger_depth under the top at most, half the height when lower
        want = top_z - min(0.035, 0.0325)
        approach, down, lifted = self.heights()
        self.assertAlmostEqual(down, want, delta=0.006)
        self.assertAlmostEqual(approach - down, 0.10, places=3)
        self.assertAlmostEqual(lifted - down, 0.10, places=3)
        self.assertEqual(self.robot.motions[-2][:2], ('grip', 'left'))  # the close before the lift; y 0.12 > 0: left

    def test_a_named_arm_wins_over_the_side_of_the_measured_centre(self):
        out = pick(inputs='mug', arm='right')  # the mug is at y 0.12, the left side
        self.assertEqual((out['isdone'], out.get('arm')), (True, 'right'), out)

    def test_a_declared_object_found_by_text_is_picked_with_its_declared_grasp(self):
        self.shot = coloured_shot([(BLOCK, 'yellow')])
        self.boxes = {'yellow': [(box_around(BLOCK), 0.7)]}
        out = pick(inputs='yellow')
        self.assertTrue(out['isdone'], out)
        self.assertEqual(out['object'], 'pick_block')
        # the declared 15 mm grip below the top of the heavy block, not the generic finger depth
        self.assertAlmostEqual(self.heights()[1], 0.82 - 0.015, delta=0.006)

    def test_an_object_wider_than_the_gripper_is_refused_without_moving(self):
        wide = top(0.50, 0.12, 0.785, 0.05, 0.13)
        self.shot = coloured_shot([(wide, 'red')])
        self.boxes = {'mug': [(box_around(wide), 0.8)]}
        out = pick(inputs='mug')
        self.assertEqual((out['isdone'], out['code']), (False, 'grasp_failed'), out)
        self.assertIn('wider than the gripper', out['msg'])
        self.assertEqual(self.robot.motions, [])

    def test_an_object_lower_than_the_declared_minimum_is_refused_without_moving(self):
        low = top(0.50, 0.12, 0.745, 0.05, 0.08)  # 2.5 cm high
        self.shot = coloured_shot([(low, 'red')])
        self.boxes = {'mug': [(box_around(low), 0.8)]}
        out = pick(inputs='mug')
        self.assertEqual((out['isdone'], out['code']), (False, 'grasp_failed'), out)
        self.assertIn('0.030', out['msg'])
        self.assertEqual(self.robot.motions, [])
        self.assertIn('measured_min_height_m', _grasp.facts())

    def test_nothing_seen_is_absent_and_nothing_moves(self):
        self.boxes = {}
        out = pick(inputs='mug')
        self.assertEqual((out['isdone'], out['code']), (False, 'absent'), out)
        self.assertEqual(self.robot.motions, [])

    def test_a_missed_grasp_is_tried_again_with_a_new_look_of_the_same_text(self):
        self.robot.close_stops_at = 1.1  # the fingers close on nothing
        out = pick(inputs='mug')
        self.assertEqual((out['isdone'], out['code']), (False, 'grasp_failed'), out)
        self.assertEqual(self.asked(), ['mug.', 'mug.'])  # pick_trials = 2


class PlaceFreeTextTest(FreeCase):
    """place after pick: the held object was measured, the hand covers it, so the camera is not asked."""

    def setUp(self):
        super().setUp()
        self.boxes = {'mug': [(box_around(MUG), 0.8)]}
        patcher = mock.patch.object(pick_module, 'time')
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_the_release_height_follows_the_measured_facts_of_what_pick_took(self):
        self.assertTrue(pick(inputs='mug')['isdone'])
        self.robot.calls.clear()
        self.detector.calls.clear()
        self.robot.gripper['left'] = HOLD_RAD
        out = place(inputs='mug>>0.6,0.2,0.74')
        self.assertTrue(out['isdone'], out)
        self.assertEqual(self.detector.calls, [])  # no look at the held mug at all
        release = [c[2][2] for c in self.robot.motions if c[0] == 'movel'][1]
        facts = pick_module._held.get('left') or {}
        self.assertEqual(facts, {})  # forgotten after the release
        # target z + the measured grasp offset (half the height 0.0325 under the finger depth: 0) + the clearance
        self.assertAlmostEqual(release, 0.74 + 0.0 + 0.01, delta=0.006)

    def test_pick_remembers_the_measured_facts_for_place(self):
        self.assertTrue(pick(inputs='mug')['isdone'])
        held = pick_module._held['left']
        self.assertEqual((held['name'], held['measured']), ('mug', True))
        self.assertAlmostEqual(_grasp.held_size(held, _grasp.facts())[0], 0.0325, delta=0.006)

    def test_a_free_text_target_is_found_and_stood_on_by_its_measured_top(self):
        self.shot = coloured_shot([(MUG, 'red')])
        self.robot.gripper['left'] = HOLD_RAD
        out = place(inputs='block>>mug')
        self.assertTrue(out['isdone'], out)
        self.assertAlmostEqual(out['target'][2], 0.7525, delta=0.006)  # where the mug was found
        release = [c[2][2] for c in self.robot.motions if c[0] == 'movel'][1]
        # on top of it: its top (0.0325) plus what hangs below the grasp point of the block, plus the clearance
        self.assertGreater(release, 0.7525 + 0.0325)


class DeclaredTest(unittest.TestCase):
    def test_the_measured_limits_are_declared_with_their_origin(self):
        facts = json_facts()
        self.assertEqual(facts['measured_min_height_m']['source'], 'assumed')
        self.assertGreater(facts['measured_min_height_m']['value'], 0)


def json_facts():
    import json
    return json.loads(_grasp.DATA_FILE.read_text())


if __name__ == '__main__':
    unittest.main()
