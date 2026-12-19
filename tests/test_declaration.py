"""robot.yaml: what the robot service declares, its variants, and that no number drifts from the profile."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helper next to the tests, also under -m unittest
from body_needed import needs_body  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DECLARATION = ROOT / 'robot.yaml'


def load(variant=None, backend=None, path=DECLARATION):
    from robot_body.unified.declaration import load_declaration
    return load_declaration(path, variant, backend)


def profile_data():
    return yaml.safe_load((ROOT / 'profile' / 'ffw_bg2.yaml').read_text())


@needs_body
class DefaultVariant(unittest.TestCase):
    def test_ffw_bg2_has_arms_grippers_and_cameras_but_no_base(self):  # D1: was "the default is ffw_bg2"; the default is the SG2 now
        made = load('ffw_bg2', 'mujoco')
        self.assertEqual((made.robot, made.variant, made.status), ('aiworker', 'ffw_bg2', 'supported'))
        self.assertEqual(made.provides(), ('joints', 'gripper', 'camera'))
        made.require_supported()

    def test_joint_facts_equal_the_profile(self):
        declared = load('ffw_bg2').capabilities['joints']['joints']  # D1: named, the default is the SG2 now
        joints = profile_data()['joints']  # the declaration reads them from the profile: all 19, the finger joints too
        self.assertEqual(sorted(declared), sorted(j['name'] for j in joints))  # lift, head, 2 x (7 + finger)
        for joint in joints:
            for key in ('lower', 'upper', 'home', 'max_velocity'):
                self.assertEqual(declared[joint['name']][key], joint[key]['value'], (joint['name'], key))
            self.assertEqual(declared[joint['name']]['kind'], joint['kind'])

    def test_named_poses_equal_the_profile(self):
        self.assertEqual(load('ffw_bg2').poses, profile_data()['poses'])  # D1: named, the default is the SG2 now

    def test_the_gripper_mapping_equals_the_hardware_facts_and_the_grasp_data(self):
        gripper = load().capabilities['gripper']
        facts = profile_data()['hardware_facts']['grippers']
        grasp = json.loads((ROOT / 'aiworker_robot' / 'configs' / 'grasp.json').read_text())
        self.assertEqual(sorted(gripper['grippers']), ['left', 'right'])
        for arm, spec in gripper['grippers'].items():
            self.assertEqual(spec['joint'], grasp['gripper_joint']['value'][arm])
            self.assertEqual(spec['max_width'] * 1000, facts['opening_mm']['value'][1])
            self.assertEqual(spec['joint_open'], facts['joint_at_open_rad']['value'])
            self.assertEqual(spec['joint_closed'], facts['joint_at_closed_rad']['value'])
            self.assertEqual(spec['joint_closed'], grasp['gripper_closed_rad']['value'])

    def test_the_cameras_are_the_ones_the_dashboard_shows(self):
        from aiworker_robot import site
        cameras = load('ffw_bg2').capabilities['camera']['cameras']  # D1: the SG2 declares no camera; the BG2's are these
        self.assertEqual(sorted(cameras), sorted(site.CAMERAS))
        for spec in cameras.values():
            self.assertEqual((spec['width'], spec['height']), (640, 480))

    def test_both_arms_have_a_tool_for_straight_lines(self):
        joints = load().capabilities['joints']
        self.assertEqual({arm: t['link'] for arm, t in joints['tools'].items()},
                         {'left': 'arm_l_link7', 'right': 'arm_r_link7'})
        self.assertEqual(joints['groups']['left'], ['arm_l_joint%d' % i for i in range(1, 8)])

    def test_a_robot_value_in_a_backend_section_is_a_load_error(self):
        from robot_body.unified.declaration import DeclarationError
        with tempfile.TemporaryDirectory() as folder:
            shutil.copy(DECLARATION, folder)
            shutil.copytree(ROOT / 'variants', Path(folder) / 'variants')
            shutil.copytree(ROOT / 'profile', Path(folder) / 'profile')  # the declaration reads its joints from the profile
            copy = Path(folder) / 'robot.yaml'
            data = yaml.safe_load(copy.read_text())
            data['backends']['mujoco']['max_velocity'] = 1.0
            copy.write_text(yaml.safe_dump(data))
            with self.assertRaises(DeclarationError) as raised:
                load(path=copy)
        self.assertIn('only environment keys', str(raised.exception))


@needs_body
class Skeletons(unittest.TestCase):
    def refusal(self, variant):
        from robot_body.unified.declaration import DeclarationError
        made = load(variant)
        self.assertEqual(made.status, 'skeleton')
        with self.assertRaises(DeclarationError) as raised:
            made.require_supported()
        self.assertIn('ffw_bg2', str(raised.exception))  # says what does work
        return made

    def test_sg2_adds_a_base_and_is_supported_since_d1(self):  # D1: the SG2 is the default robot, no longer a skeleton
        made = load('ffw_sg2')
        self.assertEqual(made.status, 'supported')
        made.require_supported()
        self.assertIn('base', made.capabilities)
        self.assertIn('joints', made.capabilities)  # inherited from the family

    def test_sh5_has_hands_instead_of_grippers_and_is_refused(self):
        made = self.refusal('ffw_sh5')
        self.assertNotIn('gripper', made.capabilities)
        self.assertIn('camera', made.capabilities)

    def test_a_variant_file_says_only_what_differs(self):
        for path in (ROOT / 'variants').glob('*.yaml'):
            child = yaml.safe_load(path.read_text())
            self.assertEqual(child['extends'], '../robot.yaml')
            self.assertLessEqual(set(child), {'extends', 'status', 'capabilities', 'shadow'}, path.name)


if __name__ == '__main__':
    unittest.main()
