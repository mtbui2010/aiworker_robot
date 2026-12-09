"""profile/ffw_sg2.yaml and variants/ffw_sg2.yaml: the real FFW-SG2 as data, checked against its URDF copy.

Limits come from the URDF (sourced); everything not measured is `assumed`; the gripper open/close angles (URDF limits)
and the poses pick_ready / work_ready (found by kinematics) are assumed too (tests/test_one_profile.py checks them).
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helper next to the tests, also under -m unittest
from body_needed import needs_body  # noqa: E402

from aiworker_robot import profile  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / 'profile' / 'ffw_sg2.yaml'
URDF = ROOT / 'profile' / 'ffw_sg2' / 'ffw_sg2_follower.urdf'

JOINTS = (  # same order as ffw_bg2: lift, head, left arm + gripper, right arm + gripper
    ['lift_joint', 'head_joint1', 'head_joint2']
    + ['arm_l_joint%d' % i for i in range(1, 8)] + ['gripper_l_joint1']
    + ['arm_r_joint%d' % i for i in range(1, 8)] + ['gripper_r_joint1'])
CONTROLLERS = {  # joints of each joint_trajectory_controller on the robot (controller yaml in SOURCE.md)
    'arm_l_controller': ['arm_l_joint%d' % i for i in range(1, 8)] + ['gripper_l_joint1'],
    'arm_r_controller': ['arm_r_joint%d' % i for i in range(1, 8)] + ['gripper_r_joint1'],
    'head_controller': ['head_joint1', 'head_joint2'],
    'lift_controller': ['lift_joint'],
}


def urdf_limits():
    """{joint: (lower, upper, velocity)} read from the URDF copy."""
    out = {}
    for joint in ET.parse(URDF).getroot().findall('joint'):
        limit = joint.find('limit')
        if limit is not None and joint.get('type') in ('revolute', 'prismatic') and 'wheel' not in joint.get('name'):
            out[joint.get('name')] = (float(limit.get('lower')), float(limit.get('upper')), float(limit.get('velocity')))
    return out


class Files(unittest.TestCase):
    def test_the_urdf_copy_has_a_source_note_with_the_license(self):
        note = (ROOT / 'profile' / 'ffw_sg2' / 'SOURCE.md').read_text()
        for word in ('Apache-2.0', 'ROBOTIS', 'ffw_sg2_follower.urdf'):
            self.assertIn(word, note)
        self.assertTrue(URDF.is_file())


class RobotBodySection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = yaml.safe_load(PROFILE.read_text())
        cls.joints = {j['name']: j for j in cls.data['joints']}

    def test_19_joints_in_the_bg2_order(self):
        self.assertEqual([j['name'] for j in self.data['joints']], JOINTS)

    def test_the_controllers_cover_exactly_the_profile_joints(self):
        contract = self.data['contract']['controllers']
        self.assertEqual(contract['source'], 'sourced')
        self.assertEqual(contract['value'], CONTROLLERS)
        self.assertEqual(sorted(sum(CONTROLLERS.values(), [])), sorted(JOINTS))

    def test_limits_are_the_urdf_limits_and_sourced(self):
        limits = urdf_limits()
        for name in JOINTS:
            joint = self.joints[name]
            self.assertEqual((joint['lower']['value'], joint['upper']['value']), limits[name][:2], name)
            self.assertEqual((joint['lower']['source'], joint['upper']['source']), ('sourced', 'sourced'), name)
            self.assertIn('ffw_sg2_follower.urdf', joint['lower']['ref'], name)

    def test_the_wrist_joint7_limits_differ_from_the_bg2_ones(self):
        self.assertEqual((self.joints['arm_l_joint7']['lower']['value'], self.joints['arm_l_joint7']['upper']['value']),
                         (-1.5804, 1.8201))
        self.assertEqual((self.joints['arm_r_joint7']['lower']['value'], self.joints['arm_r_joint7']['upper']['value']),
                         (-1.8201, 1.5804))

    def test_speed_caps_and_steps_are_our_assumed_values_below_the_urdf_speed(self):
        limits = urdf_limits()
        for name in JOINTS:
            joint = self.joints[name]
            self.assertEqual(joint['max_velocity']['source'], 'assumed', name)
            self.assertLess(joint['max_velocity']['value'], limits[name][2], name)
            self.assertEqual(joint['max_step']['source'], 'assumed', name)
        self.assertEqual(self.joints['arm_l_joint1']['max_velocity']['value'], 0.5)  # rad/s, the one-goal-move speed
        self.assertEqual(self.joints['arm_l_joint1']['max_step']['value'], 3.2)  # rad per command: the profile owns the cap (one-goal-move)
        self.assertEqual(self.joints['lift_joint']['max_step']['value'], 0.5)  # m per command

    def test_home_is_the_robots_own_zero_pose(self):
        for name in JOINTS:
            self.assertEqual(self.joints[name]['home']['value'], 0.0, name)
            self.assertIn('initial_positions', self.joints[name]['home']['ref'], name)

    def test_ready_is_all_zero_and_the_found_poses_are_flagged_assumed(self):
        self.assertEqual(set(self.data['poses']), {'ready', 'pick_ready', 'work_ready', 'grasp_ready'})  # the others: found by kinematics (grasp_ready: job B2)
        self.assertEqual(self.data['poses']['ready'], {name: 0.0 for name in JOINTS})
        facts = self.data['hardware_facts']['poses']
        for pose in ('ready', 'pick_ready', 'work_ready'):
            self.assertEqual(facts[pose]['source'], 'assumed', pose)
            self.assertIsNotNone(facts[pose]['value'], pose)

    @needs_body
    def test_robot_body_checks_the_profile(self):
        from robot_body.profile.loader import load_profile
        loaded = load_profile(PROFILE)
        self.assertEqual(loaded.names(), JOINTS)
        self.assertEqual(loaded.joint('lift_joint').unit, 'm')


class FactTree(unittest.TestCase):
    """The `hardware_facts` tree of the same file, as aiworker_robot/profile.py gives it (read by robot_body's loader)."""

    @classmethod
    def setUpClass(cls):
        cls.p = profile.load('ffw_sg2')

    def test_it_loads_and_names_the_robot(self):
        self.assertEqual(profile.check(self.p), [])
        self.assertEqual(profile.value(self.p, 'variant'), 'ffw_sg2')
        self.assertEqual(profile.value(self.p, 'arms.joints_per_arm'), 7)

    def test_joint_names_are_known_facts(self):
        names = profile.value(self.p, 'arms.joint_names')
        self.assertEqual(names, {'left': JOINTS[3:10], 'right': JOINTS[11:18]})
        self.assertEqual(profile.value(self.p, 'lift.joint_name'), 'lift_joint')

    def test_gripper_angles_are_the_urdf_limits_and_sourced_from_the_robot_measurement(self):
        self.assertEqual(profile.value(self.p, 'grippers.joint_at_open_rad'), 0.0)  # lower limit of gripper_*_joint1
        self.assertEqual(profile.value(self.p, 'grippers.joint_at_closed_rad'), 1.1)  # upper limit
        for key in ('joint_at_open_rad', 'joint_at_closed_rad', 'opening_mm'):  # measured on the robot 2026-12-09
            self.assertEqual(self.p['grippers'][key]['source'], 'sourced', key)
        self.assertIn('sg2_gripper_measurement.md', self.p['grippers']['joint_at_closed_rad']['ref'])

    def test_the_swerve_base_exists_but_base_motion_is_not_offered(self):
        self.assertEqual(profile.value(self.p, 'base.type'), 'swerve')
        self.assertFalse(profile.has(self.p, 'base_motion'))
        self.assertTrue(profile.has(self.p, 'arms_bimanual'))

    @needs_body
    def test_the_model_facts_point_at_the_urdf_copy(self):
        tool = profile.load_body('ffw_sg2').tool  # robot_body's `tool` field
        self.assertEqual(ROOT / tool['urdf'].value, URDF)
        self.assertEqual(tool['tool_link'].value['left'], 'end_effector_l_link')


@needs_body
class Variant(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from robot_body.unified.declaration import load_declaration
        cls.made = load_declaration(ROOT / 'robot.yaml', 'ffw_sg2', None)
        cls.data = yaml.safe_load(PROFILE.read_text())

    def test_it_is_supported_since_d1_so_that_make_run_accepts_the_default(self):  # D1: was "stays a skeleton that make run refuses"
        self.assertEqual(self.made.status, 'supported')
        self.made.require_supported()
        self.assertIn('base', self.made.capabilities)

    def test_the_declared_joints_equal_the_sg2_profile(self):
        declared = self.made.capabilities['joints']['joints']
        joints = self.data['joints']  # read from the profile by the declaration: all 19, the finger joints too
        self.assertEqual(sorted(declared), sorted(j['name'] for j in joints))
        for joint in joints:
            for key in ('lower', 'upper', 'home', 'max_velocity'):
                self.assertEqual(declared[joint['name']][key], joint[key]['value'], (joint['name'], key))

    def test_the_tool_is_the_urdf_end_effector_frame(self):
        tools = self.made.capabilities['joints']['tools']
        for arm, letter in (('left', 'l'), ('right', 'r')):
            self.assertEqual(tools[arm]['link'], 'arm_%s_link7' % letter)
            self.assertEqual(tools[arm]['position'], [0.0, 0.0, -0.215])  # end_effector_*_joint of the URDF

    def test_the_default_variant_is_the_sg2_since_d1(self):  # D1: was "untouched" (ffw_bg2)
        from robot_body.unified.declaration import load_declaration
        self.assertEqual(load_declaration(ROOT / 'robot.yaml', None, 'mujoco').variant, 'ffw_sg2')


class Selection(unittest.TestCase):
    """skills/_robot_data.py picks the profile by AIWORKER_PROFILE (default ffw_bg2)."""

    def setUp(self):
        from aiworker_robot.skills import _robot_data
        self.data = _robot_data

    def with_env(self, name):
        env = {k: v for k, v in os.environ.items() if k != 'AIWORKER_PROFILE'}
        if name is not None:
            env['AIWORKER_PROFILE'] = name
        return mock.patch.dict(os.environ, env, clear=True)

    def test_default_is_ffw_sg2(self):  # D1: was test_default_is_ffw_bg2; the SG2 is the default robot now
        with self.with_env(None):
            self.assertEqual(self.data.limits('arm_l_joint7'), (-1.5804, 1.8201))
            self.assertEqual(set(self.data.pose('ready').values()), {0.0})

    def test_ffw_bg2_by_environment(self):  # D1: the old default's assertions, now selected by name
        with self.with_env('ffw_bg2'):
            self.assertEqual(self.data.limits('arm_l_joint7'), (-1.8201, 1.5804))
            self.assertEqual(self.data.pose('pick_ready')['arm_l_joint2'], 0.925)  # the bg2 pose, as before

    def test_an_empty_value_is_the_default(self):
        with self.with_env(''):
            self.assertEqual(self.data.limits('arm_l_joint7'), (-1.5804, 1.8201))  # D1: the SG2's

    def test_ffw_sg2_by_environment(self):
        with self.with_env('ffw_sg2'):
            self.assertEqual(self.data.limits('arm_l_joint7'), (-1.5804, 1.8201))
            self.assertEqual(set(self.data.pose('ready').values()), {0.0})
            self.assertEqual(self.data.home('lift_joint'), 0.0)

    def test_sg2_has_its_own_pick_ready_and_an_unknown_pose_is_said(self):
        from aiworker_robot.skills._common import SkillError
        with self.with_env('ffw_sg2'):
            self.assertEqual(self.data.pose('pick_ready')['arm_l_joint2'], 0.677)  # found by kinematics, not the BG2's 0.925
            with self.assertRaises(SkillError) as raised:
                self.data.pose('no_such_pose')
        self.assertIn('unknown pose', str(raised.exception))

    def test_a_missing_profile_is_a_skill_error_not_a_crash(self):
        from aiworker_robot.skills._common import SkillError
        with self.with_env('no_such_robot'):
            with self.assertRaises(SkillError) as raised:
                self.data.limits('lift_joint')
        self.assertIn('no_such_robot', str(raised.exception))

    def test_a_path_like_name_is_refused(self):
        from aiworker_robot.skills._common import SkillError
        with self.with_env('../robot'):
            with self.assertRaises(SkillError):
                self.data.limits('lift_joint')


if __name__ == '__main__':
    unittest.main()
