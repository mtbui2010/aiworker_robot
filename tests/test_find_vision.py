"""find with a declared detector: what it asks, what it answers, and that nothing ever falls back to the truth."""
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fake_arm import HOLD_RAD, FakeArm  # noqa: E402
from fake_detector import FakeDetector, seen  # noqa: E402
from test_find_identity import coloured_shot  # noqa: E402
from test_locate3d import box_around, top  # noqa: E402

from aiworker_robot.configs import sage_namemap, tasks  # noqa: E402
from aiworker_robot.skills import find as find_module  # noqa: E402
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

    def test_the_detector_gets_the_table_words_the_model_and_the_configured_thresholds(self):
        find(inputs='pick_cube', camera='wrist_l_cam')
        self.assertEqual(self.shots, ['wrist_l_cam'])
        self.assertEqual(self.detector.calls,
                         [{'model': 'test-model', 'prompt': ALL_WORDS, 'box_threshold': 0.35, 'text_threshold': 0.3}])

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

    def test_an_unknown_name_is_refused_before_a_picture(self):
        self.failed(find(inputs='banana'), 'unsupported', 'unknown object banana')
        self.assertEqual(self.shots, [])

    def test_a_bad_role_is_an_error_not_ground_truth(self):
        self.detector.broken = "SERVER_CONFIGS role 'detector': unknown connection 'visionserve'"
        self.failed(find(inputs='cube'), 'perception_unavailable', 'unknown connection')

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

    def test_a_robot_agent_without_server_configs_is_an_error(self):
        with mock.patch.dict(sys.modules, {'robot_agent.core.server_configs': None}):
            self.failed(find(inputs='cube'), 'unsupported', 'SERVER_CONFIGS')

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
    def test_without_a_detector_role_the_scene_truth_answers_as_before(self):
        self.detector.declared = False
        out = find(inputs='cube')
        self.assertEqual(out['ins']['cube'], {'loc_3d': [9.0, 9.0, 9.0], 'pose_3d': [9.0, 9.0, 9.0, 0.0, 0.0, 0.0],
                                              'body': 'pick_cube', 'source': 'sim_ground_truth'})
        self.assertEqual((self.shots, self.detector.calls), ([], []))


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
    def test_the_robot_declares_the_detector_and_its_thresholds(self):
        self.assertEqual(tasks.SERVER_CONFIGS, {'detector': {'kind': 'visions', 'connection': 'visionserve',
                                                             'model': 'grounded-sam'}})
        self.assertEqual(sorted(tasks.FIND_CONFIGS), ['box_threshold', 'colour_hues_deg', 'look_head_ry',
                                                      'text_threshold', 'trials'])

    def test_every_object_name_has_words_and_grasp_data(self):
        from aiworker_robot.skills import _grasp
        sizes = _grasp.facts()['objects']
        for name, entry in sage_namemap.OBJECTS.items():
            self.assertTrue(entry['words'], name)
            self.assertIn(entry['body'], sizes, name)


class RealCoreTest(unittest.TestCase):
    """The real robot_agent look-up over this package's configs/tasks.py (skips without a core that has it)."""

    def setUp(self):
        try:
            from robot_agent.core import server_configs
            from robot_agent import state
        except ImportError:
            self.skipTest('needs robot_agent with SERVER_CONFIGS')
        self.assertTrue(server_configs.KINDS)
        devices = SimpleNamespace(pools=lambda: [])  # a location with no connection at all
        for patcher in (mock.patch.dict(os.environ, ROBOT_SKILLS_PKG='aiworker_robot'),
                        mock.patch.object(state, 'current', lambda: SimpleNamespace(dm=devices, cm=None))):
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_a_location_without_the_vision_connection_is_told_what_to_add(self):
        out = find(inputs='cube')
        self.assertFalse(out['isdone'], out)
        self.assertEqual(out['code'], 'perception_unavailable')
        self.assertIn("unknown connection 'visionserve'", out['msg'])


if __name__ == '__main__':
    unittest.main()
