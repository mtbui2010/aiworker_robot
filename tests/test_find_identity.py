"""A detection is a find only when the object seen has the declared size, shape and colour; all names compete.

The fake detector answers as the real one was seen to: it puts a box on whatever looks nearest to the words, so a
box for a name proves nothing by itself.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import json
import os
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fake_arm import FakeArm  # noqa: E402
from fake_detector import FakeDetector, seen  # noqa: E402
from test_locate3d import box_around, shot_of, top  # noqa: E402

from aiworker_robot.configs import tasks  # noqa: E402
from aiworker_robot.skills import find as find_module  # noqa: E402
from aiworker_robot.skills.find import find  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
TABLE_RGB = (184, 140, 89)  # the wood of the scenes
RGB = {'red': (217, 38, 31), 'blue': (38, 76, 217), 'yellow': (242, 204, 38)}


def round_top(x, y, z, diameter):
    """A round top: the sixth value marks it for shot_of."""
    return top(x, y, z, diameter, diameter) + ('round',)


CUBE = top(0.455, 0.14, 0.76)                           # 4 cm box, 4 cm high, red
CYLINDER = round_top(0.545, 0.14, 0.80, 0.06)           # 6 cm round, 8 cm high, blue
BLOCK = top(0.50, 0.055, 0.82, 0.06, 0.06)              # 6 cm box, 10 cm high, yellow
RED_CYLINDER = round_top(0.46, 0.06, 0.80, 0.05)       # 5 cm round, 8 cm high, red
BLUE_BOX = top(0.50, 0.12, 0.79, 0.06, 0.06)            # 6 cm box, 7 cm high, blue


def coloured_shot(things):
    """An rgbd_shot of [(top, colour)] on the wooden table, with the pixels as rgb8 bytes."""
    tops = [thing for thing, _ in things]
    shot = shot_of(tops)
    pixels = bytearray(bytes(TABLE_RGB) * (shot['width'] * shot['height']))
    for number, (thing, colour) in enumerate(things):
        alone = shot_of([thing])['depth_m']
        floor = max(alone)  # the table's depth: this thing is not seen there
        for index, depth in enumerate(alone):
            if depth == shot['depth_m'][index] and depth < floor:
                pixels[3 * index:3 * index + 3] = bytes(RGB[colour])
    return dict(shot, isdone=True, msg='ok', rgb=bytes(pixels), rgb_jpeg=b'jpeg')


class IdentityCase(unittest.TestCase):
    def setUp(self):
        self.answers = {}  # words -> [(top, score)]: the boxes the detector puts on things for these words
        self.detector = FakeDetector(
            lambda words, image: [seen(words, box_around(thing), score)
                                  for thing, score in self.answers.get(words, [])]).install(self)
        self.detector.thresholds.update(tasks.FIND_CONFIGS)
        FakeArm().install(self)
        self.things = []
        for patcher in (mock.patch.object(find_module._vision, 'rgbd_shot',
                                          lambda node=None, camera='head_cam': coloured_shot(self.things)),
                        mock.patch.object(find_module._vision, 'tilt_head', lambda pitch: None),
                        mock.patch.dict(os.environ, AIWORKER_SCENE_URL='http://127.0.0.1:1')):  # never a real sim
            patcher.start()
            self.addCleanup(patcher.stop)

    def absent(self, name):
        out = find(inputs=name)
        self.assertEqual((out['isdone'], out['code'], out['ins']), (False, 'absent', {}), out)
        return out

    def found(self, name, at):
        out = find(inputs=name)
        self.assertTrue(out['isdone'], out)
        for got, want in zip(out['ins'][name]['loc_3d'], at):
            self.assertAlmostEqual(got, want, delta=0.006, msg=out)
        return out['ins'][name]


class FalsePositiveTest(IdentityCase):
    def test_an_absent_red_cylinder_is_not_the_blue_cylinder(self):
        self.things = [(CYLINDER, 'blue')]
        self.answers = {'red cylinder': [(CYLINDER, 0.5)]}  # asked alone, the detector boxes the blue one
        self.absent('red cylinder')

    def test_an_absent_cube_is_not_the_yellow_block(self):
        self.things = [(BLOCK, 'yellow')]
        self.answers = {'red cube': [(BLOCK, 0.6)]}
        self.absent('cube')

    def test_the_right_colour_with_the_wrong_height_is_not_the_object(self):
        self.things = [(RED_CYLINDER, 'red')]  # 8 cm high: not the 4 cm cube
        self.answers = {'red cube': [(RED_CYLINDER, 0.6)]}
        self.absent('cube')

    def test_the_right_size_with_the_wrong_colour_is_not_the_object(self):
        self.things = [(CUBE, 'blue')]
        self.answers = {'red cube': [(CUBE, 0.8)]}
        self.absent('cube')

    def test_a_square_top_is_not_a_cylinder(self):
        self.things = [(BLUE_BOX, 'blue')]
        self.answers = {'blue cylinder': [(BLUE_BOX, 0.7)]}
        self.absent('cylinder')


class CompetitionTest(IdentityCase):
    def test_all_known_names_go_into_one_request(self):
        find(inputs='cube')
        self.assertEqual([call['prompt'] for call in self.detector.calls[:1]],
                         ['red cube. blue cylinder. yellow block. red cylinder. blue box.'])

    def test_a_higher_scoring_wrong_label_does_not_hide_the_object(self):
        # seen on the real detector: a red cylinder scores higher as "red cube" than as "red cylinder"
        self.things = [(RED_CYLINDER, 'red')]
        self.answers = {'red cube': [(RED_CYLINDER, 0.48)], 'red cylinder': [(RED_CYLINDER, 0.36)]}
        entry = self.found('red cylinder', [0.46, 0.06, 0.76])
        self.assertEqual((entry['count'], entry['score']), (1, 0.36))
        self.absent('cube')

    def test_each_of_five_things_goes_to_its_own_name(self):
        self.things = [(CUBE, 'red'), (CYLINDER, 'blue'), (BLOCK, 'yellow')]
        every = [(CUBE, 0.6), (CYLINDER, 0.5), (BLOCK, 0.4)]
        self.answers = {words: every for words in
                        ('red cube', 'blue cylinder', 'yellow block', 'red cylinder', 'blue box')}
        self.found('cube', [0.455, 0.14, 0.74])
        self.found('cylinder', [0.545, 0.14, 0.76])
        self.found('block', [0.50, 0.055, 0.77])
        self.absent('red cylinder')
        self.absent('blue box')

    def test_a_label_the_request_did_not_name_is_ignored(self):
        self.things = [(CUBE, 'red')]
        self.detector.answer = lambda words, image: [seen('toy', box_around(CUBE), 0.9)]
        self.absent('cube')


class TrialsTest(IdentityCase):
    def test_a_second_picture_is_taken_for_what_the_first_missed(self):
        self.things = [(CUBE, 'red')]
        calls = []

        def second_time(words, image):
            calls.append(words)
            return [seen(words, box_around(CUBE), 0.6)] if words == 'red cube' and calls.count(words) > 1 else []

        self.detector.answer = second_time
        self.detector.thresholds['trials'] = 2
        self.found('cube', [0.455, 0.14, 0.74])
        self.assertEqual(len(self.detector.calls), 2)


class DeclaredDataTest(unittest.TestCase):
    def test_colour_and_shape_follow_the_scene_files(self):
        objects = json.loads((ROOT / 'aiworker_robot' / 'configs' / 'grasp.json').read_text())['objects']
        materials = {'red_item': 'red', 'blue_item': 'blue', 'yellow_item': 'yellow', 'tote_blue': 'blue',
                     'cardboard': 'cardboard'}
        shapes = {'box': 'box', 'cylinder': 'round'}
        for path in sorted((ROOT / 'sim' / 'scenes').glob('*.xml')):
            for body in ET.parse(path).getroot().iter('body'):
                name = body.get('name', '')
                if not name.startswith('pick_'):
                    continue
                geom = body.find('geom')
                self.assertEqual(objects[name]['colour'], materials[geom.get('material')], name)
                self.assertEqual(objects[name]['shape'], shapes[geom.get('type')], name)

    def test_every_colour_of_a_findable_object_has_a_hue_range(self):
        from aiworker_robot.configs import sage_namemap
        from aiworker_robot.skills import _grasp
        sizes = _grasp.facts()['objects']
        for name, entry in sage_namemap.OBJECTS.items():
            self.assertIn(sizes[entry['body']]['colour'], tasks.FIND_CONFIGS['colour_hues_deg'], name)


if __name__ == '__main__':
    unittest.main()
