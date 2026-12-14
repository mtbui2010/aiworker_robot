"""One profile file per robot, in robot_body's format, read by the sim AND the real service through ONE reader.

Job P2 of docs/MAP.md: `tool` and `hardware_facts` are robot_body schema fields (not a second dialect), the SG2 has
finger angles and the poses pick_ready / work_ready (all `assumed`, from the URDF and from kinematics, not measured),
and the family declaration points at the profile instead of repeating its joints.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helper next to the tests, also under -m unittest
from body_needed import needs_body  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PROFILES = {name: ROOT / 'profile' / (name + '.yaml') for name in ('ffw_bg2', 'ffw_sg2')}
URDF = ROOT / 'profile' / 'ffw_sg2' / 'ffw_sg2_follower.urdf'
FINGER_REF = 'URDF limit; not measured on the robot'  # what the SG2 finger angles say about themselves
POSE_REF = 'found by kinematics on the URDF; not measured on the robot'  # what the SG2 poses say about themselves
ARM = {'left': ['arm_l_joint%d' % i for i in range(1, 8)], 'right': ['arm_r_joint%d' % i for i in range(1, 8)]}
TOOL = {'left': 'end_effector_l_link', 'right': 'end_effector_r_link'}


def body(name):
    """The RobotProfile of profile/<name>.yaml, read by robot_body's loader."""
    from robot_body.profile.loader import load_profile
    return load_profile(PROFILES[name])


def finger_limits():
    """(lower, upper) of gripper_l_joint1 in the URDF copy."""
    for joint in ET.parse(URDF).getroot().findall('joint'):
        if joint.get('name') == 'gripper_l_joint1':
            limit = joint.find('limit')
            return float(limit.get('lower')), float(limit.get('upper'))
    raise AssertionError('no gripper_l_joint1 in the URDF')


@needs_body
class OneReader(unittest.TestCase):
    """aiworker_robot.profile and the real service read the file through robot_body's load_profile, once."""

    def test_the_old_reader_is_gone_from_the_source(self):
        text = (ROOT / 'aiworker_robot' / 'profile.py').read_text()
        for word in ('import yaml', 'safe_load', 'def merge', 'def _resolve', "pop('extends'"):
            self.assertNotIn(word, text)  # no second parser, no second extends/merge, no second schema

    def test_the_fact_tree_is_the_profiles_hardware_facts(self):
        from robot_body.profile.schema import fact_tree_dict

        from aiworker_robot import profile
        for name in PROFILES:
            self.assertEqual(profile.load(name), fact_tree_dict(body(name).hardware_facts), name)

    def test_the_fact_tree_load_calls_robot_bodys_loader_once(self):
        import robot_body.profile.loader as loader

        from aiworker_robot import profile
        with mock.patch.object(loader, 'load_profile', wraps=loader.load_profile) as spy:
            profile.load('ffw_sg2')
        self.assertEqual(spy.call_count, 1)

    def test_the_real_profile_calls_robot_bodys_loader_once_and_no_other_reader(self):
        import robot_body.profile.loader as loader

        from aiworker_robot.real.profile import load_real_profile
        with mock.patch.object(loader, 'load_profile', wraps=loader.load_profile) as spy:
            real = load_real_profile('ffw_sg2')
        self.assertEqual(spy.call_count, 1)  # limits, joints and the gripper map come from one read
        self.assertEqual(real.name, 'ffw_sg2')
        text = (ROOT / 'aiworker_robot' / 'real' / 'profile.py').read_text()
        self.assertNotIn('facts.load(', text)  # the second read of the same file

    def test_the_skills_data_reads_the_same_object(self):
        from aiworker_robot.skills import _robot_data
        with mock.patch.dict(os.environ, {'AIWORKER_PROFILE': 'ffw_sg2'}):
            self.assertEqual(_robot_data.limits('arm_l_joint7'), (-1.5804, 1.8201))
            self.assertEqual(_robot_data.fact('grippers.count'), 2)


@needs_body
class FilesAreOneFormat(unittest.TestCase):
    def test_both_profiles_load_and_pass_robot_bodys_checker(self):
        from robot_body.profile.loader import load_profile
        folder = str(Path(load_profile.__code__.co_filename).resolve().parents[2])  # the folder that holds robot_body
        env = dict(os.environ, PYTHONPATH=folder + os.pathsep + os.environ.get('PYTHONPATH', ''))
        for name, path in PROFILES.items():
            self.assertEqual(len(body(name).joints), 19, name)
            done = subprocess.run([sys.executable, '-B', '-m', 'robot_body.profile', 'check', str(path)],
                                  capture_output=True, text=True, env=env, cwd=str(ROOT), timeout=60)
            self.assertEqual(done.returncode, 0, name + ': ' + done.stdout + done.stderr)

    def test_nothing_of_the_old_dialect_is_left_at_the_top_level(self):
        for name, path in PROFILES.items():
            data = yaml.safe_load(path.read_text())
            self.assertNotIn('kinematics', data, name)
            self.assertNotIn('kinematics', data['hardware_facts'], name)  # moved to `tool`
            self.assertNotIn('not part of the robot_body schema', path.read_text(), name)  # the old comment is wrong now

    def test_hardware_facts_are_filled_with_a_source_everywhere(self):
        for name in PROFILES:
            facts = body(name).hardware_facts
            for group in ('variant', 'arms', 'grippers', 'head', 'lift', 'base', 'cameras', 'capabilities'):
                self.assertIn(group, facts, (name, group))
            self.assertEqual(facts['arms']['count'].value, 2)
            self.assertEqual(facts['grippers']['opening_mm'].value, [0, 107.6])

    def test_the_sg2_tool_is_a_schema_field_with_the_urdf_and_the_tool_links(self):
        tool = body('ffw_sg2').tool
        self.assertEqual(tool['tool_link'].value, TOOL)
        self.assertEqual((tool['tool_link'].source, tool['base_frame'].value), ('sourced', 'base_link'))
        self.assertEqual(ROOT / tool['urdf'].value, URDF)  # the model the tool pose is computed on

    def test_the_bg2_has_no_tool_because_no_model_names_one(self):
        self.assertEqual(dict(body('ffw_bg2').tool), {})  # nothing is invented: its tool points are in robot.yaml

    def test_assumed_limits_stay_refused_on_the_real_robot(self):
        for name in PROFILES:
            self.assertFalse(body(name).allow_assumed_limits, name)


@needs_body
class Sg2FingersAndPoses(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profile = body('ffw_sg2')
        cls.joints = {spec.name: spec for spec in cls.profile.joints}

    def test_finger_angles_are_the_urdf_limits_and_point_at_the_robot_measurement(self):
        low, high = finger_limits()
        grippers = self.profile.hardware_facts['grippers']
        at_open, at_closed = grippers['joint_at_open_rad'], grippers['joint_at_closed_rad']
        for fact in (at_open, at_closed):
            self.assertIsNotNone(fact.value)
            self.assertTrue(low <= fact.value <= high, fact)
            self.assertEqual((fact.source, fact.ref.split(' (')[0]), ('sourced', 'docs/sg2_gripper_measurement.md'), fact)
        self.assertNotEqual(at_open.value, at_closed.value)
        self.assertEqual(sorted((at_open.value, at_closed.value)), [low, high])  # the two ends of the joint

    def test_the_finger_angles_are_the_joints_own_limits_in_the_profile(self):
        low, high = finger_limits()
        for name in ('gripper_l_joint1', 'gripper_r_joint1'):
            self.assertEqual((self.joints[name].lower.value, self.joints[name].upper.value), (low, high), name)

    def test_the_real_gripper_map_exists_now(self):
        from aiworker_robot.real.profile import load_real_profile
        real = load_real_profile('ffw_sg2')
        self.assertEqual(sorted(real.grippers), ['left', 'right'])
        low, high = finger_limits()
        for arm in real.grippers.values():
            self.assertTrue(low <= arm.angle_of(0.0) <= high and low <= arm.angle_of(arm.max_width) <= high)

    def test_the_poses_exist_inside_the_limits(self):
        self.assertEqual(set(self.profile.poses), {'ready', 'pick_ready', 'work_ready', 'grasp_ready'})  # job B2 added the pick stance
        for pose, values in self.profile.poses.items():
            for joint, value in values.items():
                low, high = self.joints[joint].lower.value, self.joints[joint].upper.value
                self.assertTrue(low <= value <= high, (pose, joint, value))

    def test_ready_stays_the_all_zero_startup_pose(self):
        self.assertEqual(self.profile.poses['ready'], {name: 0.0 for name in self.joints})

    def test_the_new_poses_move_both_arms_with_a_bent_elbow(self):
        for pose in ('pick_ready', 'work_ready'):
            for arm in ARM.values():
                self.assertEqual([j for j in arm if j not in self.profile.poses[pose]], [], pose)
                self.assertLess(self.profile.poses[pose][arm[3]], -1.0, pose)  # joint4 is the elbow

    def test_the_poses_say_how_they_were_found(self):
        facts = self.profile.hardware_facts['poses']
        for pose in ('pick_ready', 'work_ready'):
            self.assertEqual((facts[pose].source, facts[pose].ref.split(' (')[0]), ('assumed', POSE_REF), pose)
        self.assertEqual(facts['ready'].source, 'assumed')

    def test_the_tool_points_are_in_front_of_the_base_at_table_height_and_not_singular(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest('numpy is not in this python')
        from aiworker_robot.urdf_kinematics import UrdfModel
        model = UrdfModel.from_file(URDF)
        for pose in ('pick_ready', 'work_ready'):
            for side, arm in ARM.items():
                values = self.profile.poses[pose]
                q = {name: values.get(name, 0.0) for name in arm}
                tip = np.array(model.forward(TOOL[side], q)[0])
                self.assertTrue(0.3 < tip[0] < 0.6, (pose, side, tip))  # in front of the base
                self.assertTrue(0.85 < tip[2] < 1.15, (pose, side, tip))  # table height, lift at home
                self.assertTrue(0.1 < abs(tip[1]) < 0.3, (pose, side, tip))  # one hand on each side
                self.assertLess(tip[1] * (1 if side == 'left' else -1) - abs(tip[1]), 1e-9)  # left is +y, right is -y
                sigma = np.linalg.svd(jacobian(model, side, arm, q), compute_uv=False)
                self.assertGreater(sigma.min(), 0.1, (pose, side, sigma))  # far from a singularity

    def test_the_two_hands_are_mirror_images(self):
        for pose in ('pick_ready', 'work_ready'):
            values = self.profile.poses[pose]
            signs = (1, -1, -1, 1, -1, 1, -1)  # the right arm of the same shape: the mirrored joints change sign
            for left, right, sign in zip(ARM['left'], ARM['right'], signs):
                self.assertAlmostEqual(values[right], sign * values[left], places=3, msg=(pose, left))


def jacobian(model, side, names, q):
    """Geometric 6x7 Jacobian of the tool by finite differences (3 position rows, 3 angular rows)."""
    import numpy as np

    def state(values):
        pos, quat = model.forward(TOOL[side], values)
        x, y, z, w = quat
        rot = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
        return np.array(pos), rot

    base_pos, base_rot = state(q)
    columns = []
    for name in names:
        moved = dict(q, **{name: q[name] + 1e-6})
        pos, rot = state(moved)
        delta = rot @ base_rot.T
        omega = np.array([delta[2, 1] - delta[1, 2], delta[0, 2] - delta[2, 0], delta[1, 0] - delta[0, 1]]) / 2.0
        columns.append(np.concatenate([(pos - base_pos), omega]) / 1e-6)
    return np.array(columns).T


@needs_body
class DeclarationPointsAtTheProfile(unittest.TestCase):
    def test_the_family_file_and_the_variants_do_not_repeat_joint_facts(self):
        family = yaml.safe_load((ROOT / 'robot.yaml').read_text())['capabilities']['joints']
        self.assertNotIn('profile', family)  # family-profile: robot.yaml names no robot's profile, every variant names its own
        self.assertNotIn('joints', family)  # the joints come from the profile, once
        for path in (ROOT / 'variants').glob('*.yaml'):
            joints = (yaml.safe_load(path.read_text()).get('capabilities') or {}).get('joints') or {}
            self.assertNotIn('joints', joints, path.name)  # a variant overlays; it does not copy joints
            self.assertTrue(joints['profile'].startswith('../profile/'), path.name)  # each variant names its profile
        sg2 = yaml.safe_load((ROOT / 'variants' / 'ffw_sg2.yaml').read_text())['capabilities']['joints']
        self.assertEqual(sg2['profile'], '../profile/ffw_sg2.yaml')  # the variant names ITS profile

    def test_the_family_gripper_angles_are_not_overridden_for_the_sg2_any_more(self):
        sg2 = yaml.safe_load((ROOT / 'variants' / 'ffw_sg2.yaml').read_text())['capabilities']
        self.assertNotIn('gripper', sg2)  # the SG2 now has the angles; the family mapping is right for it

    def load(self, variant):
        from robot_body.unified.declaration import load_declaration
        return load_declaration(ROOT / 'robot.yaml', variant, None)

    def test_the_declared_joints_are_the_profiles_joints_for_each_variant(self):
        for variant, name in (('ffw_bg2', 'ffw_bg2'), ('ffw_sg2', 'ffw_sg2')):
            declared = self.load(variant).capabilities['joints']['joints']
            specs = {spec.name: spec for spec in body(name).joints}
            self.assertEqual(sorted(declared), sorted(specs), variant)
            for joint, spec in specs.items():
                self.assertEqual((declared[joint]['lower'], declared[joint]['upper']),
                                 (spec.lower.value, spec.upper.value), (variant, joint))

    def test_the_sg2_variant_has_the_sg2_wrist_limits_and_the_bg2_the_bg2_ones(self):
        self.assertEqual(self.load('ffw_sg2').capabilities['joints']['joints']['arm_l_joint7']['lower'], -1.5804)
        self.assertEqual(self.load('ffw_bg2').capabilities['joints']['joints']['arm_l_joint7']['lower'], -1.8201)

    def test_the_default_variant_is_the_sg2_since_d1(self):  # D1: was "untouched here" (ffw_bg2)
        from robot_body.unified.declaration import load_declaration
        self.assertEqual(load_declaration(ROOT / 'robot.yaml', None, 'mujoco').variant, 'ffw_sg2')


if __name__ == '__main__':
    unittest.main()
