"""The pi0.5 data-collection variant is only a minimal declaration; the sim default stays ffw_bg2."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import sys
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helper next to the tests, also under -m unittest
from body_needed import needs_body  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
VARIANT = ROOT / 'variants' / 'ffw_sg2_pi05.yaml'


class VariantFile(unittest.TestCase):
    def test_the_file_exists_and_says_only_what_the_declaration_tests_allow(self):
        self.assertTrue(VARIANT.is_file())
        child = yaml.safe_load(VARIANT.read_text())
        self.assertEqual(child['extends'], '../robot.yaml')  # one level only
        self.assertEqual(child['status'], 'skeleton')  # the sim cannot run it
        self.assertLessEqual(set(child), {'extends', 'status', 'capabilities'})

    def test_it_points_at_the_recorder_profile_that_holds_the_data_facts(self):
        text = VARIANT.read_text()
        self.assertIn('profiles/ffw_sg2_pi05.yaml', text)  # robot_teleop owns topics, names and fps
        for fact in ('/zed/', '/leader/', 'fps'):
            self.assertNotIn(fact, text)  # no data-collection facts here

    def test_the_default_variant_is_ffw_sg2_since_d1(self):  # D1: was "stays ffw_bg2"
        self.assertEqual(yaml.safe_load((ROOT / 'robot.yaml').read_text())['default_variant'], 'ffw_sg2')


@needs_body
class Loaded(unittest.TestCase):
    def test_it_loads_as_a_skeleton_that_make_run_refuses(self):
        from robot_body.unified.declaration import DeclarationError, load_declaration
        made = load_declaration(ROOT / 'robot.yaml', 'ffw_sg2_pi05', None)
        self.assertEqual((made.variant, made.status), ('ffw_sg2_pi05', 'skeleton'))
        self.assertIn('joints', made.capabilities)  # inherited from the family
        with self.assertRaises(DeclarationError):
            made.require_supported()

    def test_the_default_load_is_ffw_sg2_since_d1(self):  # D1: was "still ffw_bg2"
        from robot_body.unified.declaration import load_declaration
        self.assertEqual(load_declaration(ROOT / 'robot.yaml', None, 'mujoco').variant, 'ffw_sg2')


if __name__ == '__main__':
    unittest.main()
