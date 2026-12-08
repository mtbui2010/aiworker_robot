import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import copy
import tempfile
import unittest
from pathlib import Path

import yaml

from aiworker_robot import profile

PROFILE_FILE = Path(profile.__file__).with_name('profile.py')


def fact(val, source='sourced', ref='test'):
    return {'value': val, 'source': source, 'ref': ref}


class Valid(unittest.TestCase):
    def test_ffw_bg2_passes_schema(self):
        p = profile.load('ffw_bg2')
        self.assertEqual(profile.check(p), [])
        self.assertEqual(profile.value(p, 'arms.joints_per_arm'), 7)
        self.assertEqual(profile.value(p, 'grippers.opening_mm'), [0, 107.6])

    def test_every_value_has_source_and_ref(self):
        p = profile.load('ffw_bg2')
        leaves = []

        def walk(node):
            if profile.is_fact(node):
                leaves.append(node)
            else:
                for child in node.values():
                    walk(child)
        walk(p)
        self.assertGreater(len(leaves), 20)
        for leaf in leaves:
            self.assertIn(leaf['source'], profile.SOURCES)
            self.assertTrue(leaf['ref'])

    def test_unknown_value_is_null_not_invented(self):
        p = profile.load('ffw_bg2')
        self.assertIsNone(profile.value(p, 'arms.joint_names'))
        self.assertEqual(p['arms']['joint_names']['source'], 'assumed')


class Capabilities(unittest.TestCase):
    def test_bg2_has_no_base_motion(self):
        p = profile.load('ffw_bg2')
        self.assertFalse(profile.has(p, 'base_motion'))
        self.assertTrue(profile.has(p, 'arms_bimanual'))
        self.assertTrue(profile.has(p, 'lift'))

    def test_missing_capability_data_means_off(self):
        self.assertFalse(profile.has({}, 'lift'))


class Broken(unittest.TestCase):
    def setUp(self):
        self.good = profile.load('ffw_bg2')

    def test_missing_required_key_names_the_key(self):
        bad = copy.deepcopy(self.good)
        del bad['arms']['joints_per_arm']
        self.assertIn('missing required fact: arms.joints_per_arm', profile.check(bad))

    def load_changed(self, change):
        """Load a copy of the BG2 profile file whose `hardware_facts` was changed by `change(facts)`."""
        data = yaml.safe_load((profile.PROFILE_DIR / 'ffw_bg2.yaml').read_text())
        change(data['hardware_facts'])
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'x.yaml').write_text(yaml.safe_dump(data))
            return profile.load('x', tmp)

    def test_load_raises_clear_error(self):
        with self.assertRaisesRegex(profile.ProfileError, 'fps'):
            self.load_changed(lambda facts: facts.pop('fps'))

    # the source/ref rule of every fact is robot_body's (one reader): it names the path, `load` raises with its reasons
    def test_missing_source_label_is_rejected(self):
        with self.assertRaisesRegex(profile.ProfileError, r'lift.*dof.*source'):
            self.load_changed(lambda facts: facts['lift']['dof'].pop('source'))

    def test_missing_ref_is_rejected(self):
        with self.assertRaisesRegex(profile.ProfileError, r'lift.*dof.*ref'):
            self.load_changed(lambda facts: facts['lift']['dof'].__setitem__('ref', ' '))

    def test_bare_value_is_rejected(self):
        with self.assertRaisesRegex(profile.ProfileError, r'fps.*source'):
            self.load_changed(lambda facts: facts.__setitem__('fps', 30))

    def test_unknown_capability_and_base_conflict(self):
        bad = copy.deepcopy(self.good)
        bad['capabilities']['value'] = ['teleport']
        self.assertTrue(any('unknown' in p for p in profile.check(bad)))
        bad['capabilities']['value'] = ['base_motion']
        self.assertTrue(any('base_motion' in p for p in profile.check(bad)))

    def test_bad_base_type(self):
        bad = copy.deepcopy(self.good)
        bad['base']['type']['value'] = 'wheels'
        self.assertTrue(any('base.type' in p for p in profile.check(bad)))

    def test_missing_file_and_bad_name(self):
        with self.assertRaises(profile.ProfileError):
            profile.load('does_not_exist')
        with self.assertRaises(profile.ProfileError):
            profile.load('../ffw_bg2')


class Inheritance(unittest.TestCase):
    def write_pair(self, tmp, child):
        base = yaml.safe_load((profile.PROFILE_DIR / 'ffw_bg2.yaml').read_text())
        (Path(tmp) / 'parent.yaml').write_text(yaml.safe_dump(base))
        # robot_body's `extends` is a file path next to the child; the child sets only its own facts, under `hardware_facts`
        (Path(tmp) / 'kid.yaml').write_text(yaml.safe_dump({'extends': 'parent.yaml', 'hardware_facts': child}))

    def test_child_overrides_only_what_it_sets(self):
        child = {'variant': fact('kid'), 'base': {'type': fact('swerve')},
                 'capabilities': fact(['arms_bimanual', 'base_motion'], 'assumed')}
        with tempfile.TemporaryDirectory() as tmp:
            self.write_pair(tmp, child)
            p = profile.load('kid', tmp)
        self.assertEqual(profile.value(p, 'variant'), 'kid')
        self.assertEqual(profile.value(p, 'base.type'), 'swerve')
        self.assertTrue(profile.has(p, 'base_motion'))
        self.assertEqual(profile.value(p, 'arms.joints_per_arm'), 7)  # inherited
        self.assertIn('wrist_left', p['cameras'])  # inherited group kept

    def test_extends_key_is_not_profile_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.write_pair(tmp, {})
            p = profile.load('kid', tmp)
        self.assertNotIn('extends', p)
        self.assertEqual(profile.value(p, 'base.type'), 'none')  # robot base kept

    def test_cycle_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'a.yaml').write_text('extends: b.yaml\n')
            (Path(tmp) / 'b.yaml').write_text('extends: a.yaml\n')
            with self.assertRaisesRegex(profile.ProfileError, 'cycle'):
                profile.load('a', tmp)


class NoHardcodedRobot(unittest.TestCase):
    def test_code_has_no_robot_names(self):
        text = PROFILE_FILE.read_text().lower()
        for word in ('ffw', 'bg2', 'sg2', 'sh5', 'robotis', 'aiworker_robot/profile/', 'zed', 'realsense'):
            self.assertNotIn(word, text)


if __name__ == '__main__':
    unittest.main()
