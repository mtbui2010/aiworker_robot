"""configs/grasp.json must agree with the scene files and the robot profile, and mark where each number is from."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import json
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from body_needed import needs_body

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / 'aiworker_robot' / 'configs' / 'grasp.json').read_text())


def geom_extent(geom):
    """(low, high) corner of one box or cylinder geom in its body frame."""
    size = [float(v) for v in geom.get('size').split()]
    half = [size[0], size[0], size[1]] if geom.get('type') == 'cylinder' else size
    pos = [float(v) for v in geom.get('pos', '0 0 0').split()]
    return [p - h for p, h in zip(pos, half)], [p + h for p, h in zip(pos, half)]


def scene_sizes():
    """pick_* body -> (width along y, top above the origin, bottom below the origin) from the scene XML."""
    sizes = {}
    for path in sorted((ROOT / 'sim' / 'scenes').glob('*.xml')):
        for body in ET.parse(path).getroot().iter('body'):
            if body.get('name', '').startswith('pick_'):
                lows, highs = zip(*[geom_extent(g) for g in body.findall('geom')])
                low, high = [min(v) for v in zip(*lows)], [max(v) for v in zip(*highs)]
                sizes[body.get('name')] = (round(high[1] - low[1], 4), round(high[2], 4), round(-low[2], 4))
    return sizes


class GraspDataTest(unittest.TestCase):
    def test_every_graspable_body_has_the_size_of_the_scene_file(self):
        declared = {name: (o['width_m'], o['top_m'], o['bottom_m']) for name, o in DATA['objects'].items()}
        self.assertEqual(declared, scene_sizes())

    def test_every_fact_says_where_it_comes_from(self):
        facts = list(DATA['objects'].values()) + [DATA[k] for k in DATA if k not in ('objects', 'about')]
        for fact in facts:
            self.assertIn(fact.get('source'), ('sourced', 'assumed'), fact)
            self.assertTrue(fact.get('ref'), fact)

    @needs_body
    def test_gripper_numbers_match_the_profile(self):
        import yaml
        profile = yaml.safe_load((ROOT / 'profile' / 'ffw_bg2.yaml').read_text())
        joints = {j['name']: j for j in profile['joints']}
        for name in DATA['gripper_joint']['value'].values():
            self.assertEqual(DATA['gripper_open_rad']['value'], joints[name]['lower']['value'])
            self.assertEqual(DATA['gripper_closed_rad']['value'], joints[name]['upper']['value'])
        opening_mm = profile['hardware_facts']['grippers']['opening_mm']['value'][1]
        self.assertEqual(DATA['gripper_max_width_m']['value'], round(opening_mm / 1000, 4))


if __name__ == '__main__':
    unittest.main()
