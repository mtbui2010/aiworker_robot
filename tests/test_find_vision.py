"""find with a declared detector: what it asks, what it answers, and that nothing ever falls back to the truth."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fake_arm import HOLD_RAD, FakeArm  # noqa: E402
from fake_detector import FIRST, RESERVE, FakeDetector, seen  # noqa: E402
from test_find_identity import coloured_shot  # noqa: E402
from test_locate3d import box_around, top  # noqa: E402

from aiworker_robot.configs import sage_namemap, tasks  # noqa: E402
from aiworker_robot.skills import find as find_module  # noqa: E402
from aiworker_robot.skills import pick as pick_module  # noqa: E402
from aiworker_robot.skills.find import find  # noqa: E402
from aiworker_robot.skills.pick import pick, place  # noqa: E402

LEFT = top(0.46, 0.12, 0.76)   # a cube
RIGHT = top(0.54, 0.08, 0.76)  # another one
ALL_WORDS = 'red cube. blue cylinder. yellow block. red cylinder. blue box.'  # every known object, every request


class VisionCase(unittest.TestCase):
    def setUp(self):
        self.boxes = {'red cube': [(box_around(LEFT), 0.9)]}
        self.detector = FakeDetector(
            lambda words, image: [seen(words, box, score) for box, score in self.boxes.get(words, [])]).install(self)
        self.robot = FakeArm({'pick_cube': [9.0, 9.0, 9.0]}).install(self)  # the truth must never show up
        self.shots = []
        self.shot = coloured_shot([(LEFT, 'red'), (RIGHT, 'red')])
        self.tilts = []  # head pitches asked before a look
        # the URL guard: whatever a test misses must never reach a running sim on the default port
        for patcher in (mock.patch.object(find_module._vision, 'rgbd_shot', self.take),
                        mock.patch.object(find_module._vision, 'tilt_head', self.tilts.append),
                        mock.patch.dict(os.environ, AIWORKER_SCENE_URL='http://127.0.0.1:1')):
            patcher.start()
            self.addCleanup(patcher.stop)

    def take(self, node=None, camera='head_cam'):
        self.shots.append(camera)
        return self.shot

    def no_truth_and_no_motion(self):
        self.assertEqual(self.robot.calls, [])


class FoundTest(VisionCase):
    def test_the_entry_has_the_centre_the_pick_body_and_the_detection(self):
        out = find(inputs='cube')
        self.assertTrue(out['isdone'], out)
        entry = out['ins']['cube']
        self.assertEqual(sorted(entry), ['body', 'box', 'count', 'loc_3d', 'pose_3d', 'score', 'source'])
        self.assertEqual([entry[key] for key in ('body', 'source', 'score', 'count')], ['pick_cube', 'vision', 0.9, 1])
        for got, want in zip(entry['loc_3d'], [0.46, 0.12, 0.74]):
            self.assertAlmostEqual(got, want, delta=0.003)
        self.assertEqual(entry['pose_3d'], entry['loc_3d'] + [0.0, 0.0, 0.0])
        for got, want in zip(entry['box'], box_around(LEFT)):
            self.assertAlmostEqual(got, want, delta=0.05)
        self.assertEqual(out['camera'], 'head_cam')
        self.no_truth_and_no_motion()

    def test_the_detector_gets_the_table_words_and_the_configured_thresholds(self):
        find(inputs='pick_cube', camera='wrist_l_cam')
        self.assertEqual(self.shots, ['wrist_l_cam'])
        self.assertEqual(self.detector.calls,
                         [{'prompt': ALL_WORDS, 'box_threshold': 0.35, 'text_threshold': 0.3}])
        self.assertEqual(self.detector.asked, [('detector', 'visions')])

    def test_the_result_names_the_line_that_served(self):
        out = find(inputs='cube')
        self.assertEqual(out['detector'], FIRST)
        self.assertNotIn('reserve', out['msg'])

    def test_a_reserve_line_is_said_in_the_result_also_when_nothing_is_seen(self):
        self.detector.served = [RESERVE]
        for inputs in ('cube', 'block'):
            out = find(inputs=inputs)
            self.assertEqual(out['detector'], RESERVE, out)
            self.assertIn('reserve reserve-host:11435 (other-model)', out['msg'])

    def test_a_reserve_that_served_any_of_the_pictures_is_the_one_reported(self):
        self.detector.served = [RESERVE, FIRST]
        self.detector.thresholds['trials'] = 2
        self.assertEqual(find(inputs='block')['detector'], RESERVE)
        self.assertEqual(len(self.detector.calls), 2)

    def test_pick_reports_the_line_of_its_looks(self):
        self.detector.served = [RESERVE]
        out = pick(inputs='cube')
        self.assertEqual(out['detector'], RESERVE, out)
        self.assertIn('reserve', out['msg'])
        self.boxes = {}  # a failed pick says it too
        self.assertEqual(pick(inputs='cube')['detector'], RESERVE)

    def test_the_most_confident_of_several_is_taken_and_all_are_counted(self):
        self.boxes['red cube'] = [(box_around(LEFT), 0.5), (box_around(RIGHT), 0.8), (box_around(LEFT), 0.1)]
        entry = find(inputs='cube')['ins']['cube']
        self.assertEqual((entry['score'], entry['count']), (0.8, 2))  # 0.1 is under the threshold
        self.assertAlmostEqual(entry['loc_3d'][0], 0.54, delta=0.003)

    def test_one_picture_serves_all_names_and_what_was_seen_is_reported(self):
        out = find(inputs='cube, block')
        self.assertEqual((out['isdone'], out['code'], list(out['ins'])), (False, 'absent', ['cube']))
        self.assertIn('block not found', out['msg'])
        self.assertEqual(len(self.shots), 1)
        self.no_truth_and_no_motion()

    def test_a_low_score_or_another_label_is_not_found(self):
        for detections in ([seen('red cube', box_around(LEFT), 0.2)], [seen('table', box_around(LEFT), 0.9)], []):
            self.detector.answer = lambda words, image, found=detections: found
            out = find(inputs='cube')
            self.assertEqual((out['isdone'], out['code'], out['ins']), (False, 'absent', {}), out)
        self.no_truth_and_no_motion()

    def test_a_box_without_a_usable_top_is_not_found_and_says_why(self):
        self.boxes['red cube'] = [([0, 0, 30, 30], 0.9)]  # bare table: much larger than a cube
        out = find(inputs='cube')
        self.assertEqual((out['isdone'], out['ins']), (False, {}))
        self.assertIn('top', out['msg'])


class RefusalTest(VisionCase):
    def failed(self, out, code, text):
        self.assertFalse(out['isdone'], out)
        self.assertEqual(out.get('code'), code, out)
        self.assertIn(text, out['msg'])
        self.assertNotIn('ins', out)
        self.no_truth_and_no_motion()

    def test_a_name_outside_the_table_is_no_longer_refused(self):
        # changed on the owner's request (2026-12-07, find-kcare-like): it used to be "unknown object banana" before any
        # picture; a name that is no alias now goes to the detector as text (tests/test_find_freetext.py)
        out = find(inputs='banana')
        self.assertEqual((out['isdone'], out['code'], self.shots), (False, 'absent', ['head_cam']), out)
        self.assertNotIn('unknown object', out['msg'])

    def test_an_unusable_card_is_an_error_not_ground_truth(self):
        self.detector.broken = "AI card 'detector' has no enabled line"
        self.failed(find(inputs='cube'), 'perception_unavailable', 'no enabled line')

    def test_a_server_failure_is_an_error_not_ground_truth(self):
        def down(words, image):
            raise ConnectionError('refused')
        self.detector.answer = down
        self.failed(find(inputs='cube'), 'perception_unavailable', 'refused')

    def test_bad_thresholds_are_an_error(self):
        for bad in (None, 'high', 1.5):
            self.detector.thresholds['box_threshold'] = bad
            self.failed(find(inputs='cube'), 'software', 'box_threshold')

    def test_no_picture_is_an_error(self):
        self.shot = {'isdone': False, 'msg': 'camera head_cam: HTTP 501: depth is not supported by the isaac backend'}
        self.failed(find(inputs='cube'), 'perception_unavailable', 'not supported by the isaac backend')

    def test_a_robot_agent_without_ai_cards_is_an_error(self):
        with mock.patch.dict(sys.modules, {'robot_agent.core.ai_cards': None}):
            self.failed(find(inputs='cube'), 'unsupported', 'AI cards')

    def test_a_cancelled_run_sends_no_picture_to_the_detector(self):
        with mock.patch.object(find_module._vision, 'cancel_requested', lambda: True):
            self.failed(find(inputs='cube'), 'cancelled', 'cancelled')
        self.assertEqual(self.detector.calls, [])

    def test_a_detection_that_cannot_be_read_means_find_could_not_look(self):
        found = seen('red cube', [0, 0, 1, 1], 0.9)
        found.bbox = [1.0, 2.0]  # two numbers, not four
        self.detector.answer = lambda words, image: [found]
        # not 'software' (robot_agent would stop the run) and not "not seen" (nothing was judged)
        self.failed(find(inputs='cube'), 'perception_unavailable', 'find failed: ValueError')

    def test_a_programming_error_inside_find_is_software(self):
        with mock.patch.object(find_module._vision, 'look', side_effect=AttributeError('no such thing')):
            self.failed(find(inputs='cube'), 'software', 'find failed: AttributeError')

    def test_pick_does_not_move_when_nothing_is_seen(self):
        self.boxes = {}
        out = pick(inputs='cube')
        self.assertEqual((out['isdone'], out['code']), (False, 'absent'), out)
        self.assertEqual(self.robot.motions, [])


class HeldObjectTest(VisionCase):
    """The camera does not see what the hand covers: place must not need it to."""

    def test_place_takes_the_named_held_object_from_the_name_table_not_from_the_camera(self):
        self.robot.gripper['left'] = HOLD_RAD
        out = place(inputs='cube>>0.6,0.2,0.74')
        self.assertTrue(out['isdone'], out)
        self.assertEqual((self.shots, self.detector.calls), ([], []))  # no look at the held cube at all
        release = [c[2][2] for c in self.robot.motions if c[0] == 'movel'][1]
        self.assertEqual(release, 0.75)  # the target, the aimed grasp (0 for a low cube) and the clearance

    def test_place_on_another_object_looks_for_that_one_only(self):
        self.robot.gripper['left'] = HOLD_RAD
        out = place(inputs='block>>cube')
        self.assertTrue(out['isdone'], out)
        self.assertEqual([call['prompt'] for call in self.detector.calls], [ALL_WORDS])


class NotDeclaredTest(VisionCase):
    """A running robot without the `detector` card: "not configured", never the truth, and nothing moves."""

    def setUp(self):
        super().setUp()
        self.detector.declared = False

    def refused(self, out):
        self.assertFalse(out['isdone'], out)
        self.assertEqual(out.get('code'), 'unsupported', out)  # mir_robot's code for a missing card
        self.assertIn("'detector' is not configured", out['msg'])
        self.assertIn('create it in Connections → AI', out['msg'])
        self.assertNotIn('ins', out)
        self.assertEqual((self.shots, self.tilts, self.detector.calls), ([], [], []))
        self.no_truth_and_no_motion()  # not even the scene or the joints are read

    def test_find_says_not_configured_instead_of_the_truth(self):
        self.refused(find(inputs='cube'))

    def test_pick_does_not_move(self):
        self.refused(pick(inputs='cube'))

    def test_place_of_a_named_object_does_not_move(self):
        self.robot.gripper['left'] = HOLD_RAD
        for inputs in ('cube>>0.6,0.2,0.74', 'cube>>block', 'block'):
            self.refused(place(inputs=inputs))

    def test_place_at_a_point_does_not_move_whatever_pick_remembers(self):
        self.robot.gripper['left'] = HOLD_RAD
        self.refused(place(inputs='0.6,0.2,0.74'))
        pick_module._held['left'] = 'pick_cube'
        self.refused(place(inputs='0.6,0.2,0.74'))

    def test_a_held_name_has_no_body_so_find_gives_the_reason(self):
        self.assertIsNone(find_module.body_of_held('cube'))

    def test_the_manifest_declares_the_code_for_the_three_skills(self):
        path = Path(find_module.__file__).parents[1] / 'configs' / 'manifest.yaml'
        skills = {entry['name']: entry for entry in yaml.safe_load(path.read_text())['skills']}
        # find 1.4 (was 1.3): free-text names, views, once (owner request 2026-12-07, find-kcare-like)
        for name, version in (('find', '1.4'), ('pick', '1.3'), ('place', '1.1')):
            self.assertIn('unsupported', skills[name]['errors'], name)
            self.assertEqual(skills[name]['version'], version, name)


class BareScriptTest(VisionCase):
    """robot_agent is importable, but this process runs no robot: there can be no card, as there was no role."""

    def test_without_an_agent_and_a_named_robot_the_truth_answers_and_no_card_is_asked(self):
        self.detector.running = False
        with mock.patch.dict(os.environ):
            os.environ.pop('ROBOT_SKILLS_PKG', None)
            out = find(inputs='cube')
        self.assertEqual(out['ins']['cube']['source'], 'sim_ground_truth', out)
        self.assertEqual(self.detector.asked, [])

    def test_a_named_robot_without_robot_agent_gets_no_truth(self):
        def absent(name, path=None, target=None):  # importing it fails as when it is not installed
            if name == 'robot_agent':
                raise ModuleNotFoundError('No module named %r' % name, name=name)

        finder = SimpleNamespace(find_spec=absent)
        with mock.patch.dict(os.environ, ROBOT_SKILLS_PKG='aiworker_robot'), mock.patch.dict(sys.modules), \
                mock.patch.object(sys, 'meta_path', [finder] + sys.meta_path):
            for name in [name for name in sys.modules if name.split('.')[0] == 'robot_agent']:
                del sys.modules[name]
            out = find(inputs='cube')
        self.assertEqual((out['isdone'], out.get('code')), (False, 'unsupported'), out)
        self.no_truth_and_no_motion()

    def test_a_process_of_a_named_robot_asks_the_card_even_without_an_agent(self):
        self.detector.running = False
        self.detector.broken = 'No active AgentState'
        with mock.patch.dict(os.environ, ROBOT_SKILLS_PKG='aiworker_robot'):
            out = find(inputs='cube')
        self.assertEqual((out['isdone'], out['code']), (False, 'perception_unavailable'), out)


class DeclaredCodesTest(VisionCase):
    def test_pick_and_place_declare_the_code_a_failed_look_gives_them(self):
        import yaml  # noqa: PLC0415  (only this test reads the manifest)

        manifest = yaml.safe_load((Path(find_module.__file__).parents[1] / 'configs' / 'manifest.yaml').read_text())
        errors = {spec['name']: spec['errors'] for spec in manifest['skills']}
        self.detector.broken = 'unknown connection'
        self.robot.gripper['right'] = 0.0
        self.assertIn(pick(inputs='cube')['code'], errors['pick'])
        self.robot.gripper['left'] = HOLD_RAD
        self.assertIn(place(inputs='block>>cube')['code'], errors['place'])


class RobotDataTest(unittest.TestCase):
    def test_the_robot_declares_its_ai_cards_and_the_find_thresholds(self):
        self.assertEqual(tasks.AI_CARDS, {
            'vlm': {'kind': 'vlms', 'aliases': ['llm'],
                    'servers': [{'provider': 'ollama', 'url': 'http://127.0.0.1:11434',
                                 'model': 'qwen3-vl:8b-instruct'}]},
            'stt': {'kind': 'voices', 'servers': [{'url': 'http://127.0.0.1:8000',
                                                   'model': 'deepdml/faster-whisper-large-v3-turbo-ct2'}]},
            'detector': {'kind': 'visions', 'skills': ['find', 'pick'],
                         'servers': [{'url': 'http://127.0.0.1:11435', 'model': 'grounded-sam'}]},
            'vla_bin': {'kind': 'vlas', 'servers': [{'url': 'http://127.0.0.1:11450', 'model': 'sg2-bin'}]},
        })
        self.assertFalse(hasattr(tasks, 'SERVER_CONFIGS'))
        # 'free_text' and 'select' were added on the owner's request (2026-12-07, find-kcare-like): free-text names
        self.assertEqual(sorted(tasks.FIND_CONFIGS), ['box_threshold', 'colour_hues_deg', 'free_text', 'look_head_ry',
                                                      'select', 'text_threshold', 'trials'])

    def test_every_object_name_has_words_and_grasp_data(self):
        from aiworker_robot.skills import _grasp
        sizes = _grasp.facts()['objects']
        for name, entry in sage_namemap.OBJECTS.items():
            self.assertTrue(entry['words'], name)
            self.assertIn(entry['body'], sizes, name)


class RealCoreTest(unittest.TestCase):
    """The real robot_agent card look-up (skips without a core that has it). Nothing is called: only look-ups."""

    def setUp(self):
        try:
            from robot_agent.core import ai_cards
            from robot_agent.core.ai_cards import declared  # noqa: F401  (needs requests)
            from robot_agent import state
        except ImportError:
            self.skipTest('needs robot_agent with AI cards')
        self.entries = {}  # the connections of the location, by card name
        devices = SimpleNamespace(card_entry=self.entries.get)
        patcher = mock.patch.object(state, 'current', lambda: SimpleNamespace(dm=devices, cm=None))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.assertTrue(ai_cards.CardError)

    def test_a_location_without_the_detector_card_is_not_configured(self):
        out = find(inputs='cube')
        self.assertEqual((out['isdone'], out.get('code')), (False, 'unsupported'), out)
        self.assertIn('create it in Connections → AI', out['msg'])
        self.assertNotIn('ins', out)

    def test_a_detector_card_without_an_enabled_line_is_an_error(self):
        self.entries['detector'] = SimpleNamespace(id='detector', type='visions', client=None, error='',
                                                   pool=SimpleNamespace(enabled=lambda: []))
        out = find(inputs='cube')
        self.assertFalse(out['isdone'], out)
        self.assertEqual(out['code'], 'perception_unavailable')
        self.assertIn('no enabled line', out['msg'])

    def test_the_core_takes_the_declared_cards_as_they_are(self):
        from robot_agent.core.ai_cards import declared

        cards = declared.declared_cards('aiworker_robot')
        self.assertEqual(sorted(cards), sorted(tasks.AI_CARDS))
        for name, card in cards.items():
            self.assertEqual(card['kind'], tasks.AI_CARDS[name]['kind'])


if __name__ == '__main__':
    unittest.main()
