"""profile/ffw_bg2.yaml in robot_body's RobotProfile schema: 19 joints, sourced limits, assumed home, ports.

The MJCF checks need sim/third_party (git-ignored, made by `make fetch-models`); the robot_body checks need
robot_body on PYTHONPATH. Each part skips with a clear message when its input is absent.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import ast
import re
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / 'profile' / 'ffw_bg2.yaml'
MJCF = ROOT / 'sim' / 'third_party' / 'robotis_mujoco_menagerie' / 'robotis_ffw' / 'ffw_bg2.xml'
ROS_ENV = ROOT / 'sim' / 'docker' / 'ros'
LOADER = ROOT / 'sim' / 'scripts' / 'scene_loader.py'

JOINTS = (  # MJCF actuator order = the /joint_states order we expose
    ['lift_joint', 'head_joint1', 'head_joint2']
    + ['arm_l_joint%d' % i for i in range(1, 8)] + ['gripper_l_joint1']
    + ['arm_r_joint%d' % i for i in range(1, 8)] + ['gripper_r_joint1'])


def load_body():
    """The robot_body profile module, or a skip when robot_body is not importable."""
    try:
        from robot_body import profile as body_profile
        from robot_body.ports import slots
    except ImportError:  # the base repo is a sibling checkout, found through PYTHONPATH
        raise unittest.SkipTest('robot_body is not importable: set PYTHONPATH to a robot_body checkout')
    return body_profile, slots


def read_env(path):
    """KEY=value lines of a ros/<distro>.env file as a dict."""
    pairs = (line.split('=', 1) for line in path.read_text().splitlines()
             if '=' in line and not line.lstrip().startswith('#'))
    return {key.strip(): value.strip() for key, value in pairs}


class ProfileShape(unittest.TestCase):
    """What the file says, read as plain yaml (no robot_body needed)."""

    @classmethod
    def setUpClass(cls):
        cls.data = yaml.safe_load(PROFILE.read_text())
        cls.joints = {j['name']: j for j in cls.data.get('joints', [])}

    def test_19_joints_in_actuator_order(self):
        self.assertEqual([j['name'] for j in self.data.get('joints', [])], JOINTS)

    def test_kinds_and_units(self):
        for name, joint in self.joints.items():
            prismatic = name == 'lift_joint'
            self.assertEqual(joint['kind'], 'prismatic' if prismatic else 'revolute', name)
            self.assertEqual(joint['unit'], 'm' if prismatic else 'rad', name)

    def test_lift_head_and_gripper_ranges(self):
        def rng(name):
            return self.joints[name]['lower']['value'], self.joints[name]['upper']['value']
        self.assertEqual(rng('lift_joint'), (-0.5, 0.0))
        self.assertEqual(rng('head_joint1'), (-0.2317, 0.6951))
        self.assertEqual(rng('head_joint2'), (-0.35, 0.35))
        self.assertEqual(rng('gripper_l_joint1'), (0.0, 1.1))
        self.assertEqual(rng('gripper_r_joint1'), (0.0, 1.1))

    def test_home_is_zero_and_assumed_because_there_is_no_keyframe(self):
        for name, joint in self.joints.items():
            self.assertEqual(joint['home']['value'], 0.0, name)
            self.assertEqual(joint['home']['source'], 'assumed', name)
            self.assertIn('no keyframe', joint['home']['ref'], name)

    def test_command_dim_is_19_and_the_old_17_stays_a_separate_assumed_fact(self):
        contract = self.data['contract']
        self.assertEqual(contract['command_dim']['value'], 19)
        self.assertEqual(contract['command_dim']['source'], 'sourced')
        old = contract['policy_action_dim']  # the policy layout the old profile guessed
        self.assertEqual((old['value'], old['source']), (17, 'assumed'))
        self.assertIn('head', old['ref'])  # says why it differs: the head joints are not in it

    def test_ready_pose_equals_the_scene_loader_pose(self):
        tree = ast.parse(LOADER.read_text())  # parsed, not imported: the loader needs mujoco
        ready = next(ast.literal_eval(n.value) for n in tree.body
                     if isinstance(n, ast.Assign) and n.targets[0].id == 'READY_POSE')
        self.assertEqual(self.data['poses']['ready'], ready)

    def test_old_facts_stay_readable_by_the_old_loader(self):
        from aiworker_robot import profile
        legacy = profile.load('ffw_bg2')
        self.assertEqual(profile.value(legacy, 'variant'), 'ffw_bg2')
        self.assertEqual(profile.value(legacy, 'arms.joints_per_arm'), 7)
        self.assertEqual(profile.value(legacy, 'action.dim'), 17)  # kept, assumed, now with the reason
        self.assertIn('19', legacy['action']['dim']['ref'])
        self.assertNotIn('joints', legacy)  # the new schema keys are not mixed into the old tree


class TwoSectionsAgree(unittest.TestCase):
    """The robot_body keys and the older `hardware_facts` tree sit in one file and state some facts twice: they must agree."""

    @classmethod
    def setUpClass(cls):
        data = yaml.safe_load(PROFILE.read_text())
        cls.joints = data['joints']
        cls.contract = data['contract']
        cls.old = data['hardware_facts']

    def old_value(self, dotted):
        """The value of a fact of the old tree by dotted path (arms.count)."""
        node = self.old
        for key in dotted.split('.'):
            node = node[key]
        return node['value']

    def test_policy_action_dim_equals_the_old_action_dim(self):
        self.assertEqual(self.contract['policy_action_dim']['value'], self.old_value('action.dim'))

    def test_the_old_layout_counts_add_up_to_the_policy_dim_and_the_joint_list(self):
        policy = (self.old_value('arms.count') * self.old_value('arms.joints_per_arm')
                  + self.old_value('grippers.count') * self.old_value('grippers.dof') + self.old_value('lift.dof'))
        self.assertEqual(policy, self.old_value('action.dim'))  # 2 x 7 + 2 x 1 + 1
        heads = [j for j in self.joints if j['name'].startswith('head_joint')]
        self.assertEqual(len(self.joints), policy + len(heads))  # the MJCF adds the head joints: 17 + 2 = 19
        self.assertEqual(self.contract['command_dim']['value'], len(self.joints))

    def test_the_lift_range_is_the_same_span_in_both_units(self):
        lift = next(j for j in self.joints if j['name'] == 'lift_joint')
        span_m = lift['upper']['value'] - lift['lower']['value']  # joints: -0.5 .. 0 m
        low_mm, high_mm = self.old_value('lift.range_mm')  # old tree: 0 .. 500 mm
        self.assertAlmostEqual(span_m, (high_mm - low_mm) / 1000.0)


@unittest.skipUnless(MJCF.is_file(), 'needs sim/third_party (make fetch-models)')
class AgainstTheMjcf(unittest.TestCase):
    """Limits, gains and refs are checked against the model file they cite."""

    @classmethod
    def setUpClass(cls):
        cls.data = yaml.safe_load(PROFILE.read_text())
        cls.joints = {j['name']: j for j in cls.data['joints']}
        cls.text = MJCF.read_text().splitlines()
        root = ET.parse(MJCF).getroot()
        cls.classes = cls.read_classes(root.find('default'), {})
        cls.actuators = {a.get('name'): a.get('class') for a in root.find('actuator')}

    @staticmethod
    def read_classes(node, inherited):
        """{class name: {'range': (lo, hi), 'kp': float}}; a class inherits kp from its parents."""
        found = {}
        kp = inherited.get('kp')
        position = node.find('position')
        if position is not None and position.get('kp'):
            kp = float(position.get('kp'))
        joint = node.find('joint')
        if node.get('class'):
            rng = joint.get('range') if joint is not None else None
            found[node.get('class')] = {'range': tuple(map(float, rng.split())) if rng else None, 'kp': kp}
        for child in node.findall('default'):
            found.update(AgainstTheMjcf.read_classes(child, {'kp': kp}))
        return found

    def test_actuator_names_equal_the_profile_joints(self):
        self.assertEqual(list(self.actuators), JOINTS)

    def test_limits_and_gains_equal_the_mjcf(self):
        for name, joint in self.joints.items():
            spec = self.classes[self.actuators[name]]
            self.assertEqual((joint['lower']['value'], joint['upper']['value']), spec['range'], name)
            self.assertEqual(joint['gain']['value'], spec['kp'], name)

    def test_every_ref_line_holds_the_number_it_cites(self):
        for name, joint in self.joints.items():
            for key in ('lower', 'upper', 'gain'):
                match = re.search(r'ffw_bg2\.xml:(\d+)', joint[key]['ref'])
                self.assertIsNotNone(match, '%s.%s has no file:line ref' % (name, key))
                numbers = [float(n) for n in re.findall(r'-?\d+\.?\d*', self.text[int(match.group(1)) - 1])]
                self.assertIn(float(joint[key]['value']), numbers, '%s.%s -> line %s' % (name, key, match.group(1)))

    def test_the_mjcf_has_no_keyframe(self):
        self.assertFalse(any('<keyframe' in line for line in self.text))  # why home is assumed


class AgainstRobotBody(unittest.TestCase):
    """The file passes robot_body's own checker and its port registry."""

    def test_profile_passes_the_checker_with_19_joints(self):
        body_profile, _ = load_body()
        profile = body_profile.load_profile(PROFILE)  # raises ProfileError with every reason
        self.assertEqual(len(profile.joints), 19)
        self.assertEqual(profile.names(), JOINTS)

    def test_ports_come_from_the_registry_slot_1(self):
        body_profile, slots = load_body()
        profile = body_profile.load_profile(PROFILE)
        slot = profile.ports['slot'].value
        self.assertEqual(slot, 1)  # aiworker is slot 1, kcare slot 0
        self.assertEqual(slots.check_clash({'aiworker': slot, 'kcare': 0}), [])
        for distro, offset in (('humble', 0), ('jazzy', 0)):
            ports = slots.ports_for(slot, distro)
            env = read_env(ROS_ENV / (distro + '.env'))
            self.assertNotIn('RUN_PORT', env)  # the API port follows the sim mode: the Makefile asks robot_body, not this file
            self.assertEqual((ports.scene, ports.ros_domain), (int(env['SCENE_PORT']), int(env['RUN_DOMAIN_ID'])), distro)
            self.assertEqual((ports.proof, ports.proof_domain),
                             (int(env['MATRIX_PORT']), int(env['MATRIX_DOMAIN_ID'])), distro)
            self.assertEqual((ports.api, ports.scene), (21021, 22021 + offset))  # api = mujoco sim port, no distro offset

    def test_registry_values_avoid_the_other_sim_reserved_list(self):
        _, slots = load_body()
        reserved = read_env(ROS_ENV / 'reserved.txt')
        domains = {int(x) for x in reserved['RESERVED_DOMAINS'].split(',')}
        tcp = {int(x) for x in reserved['RESERVED_PORTS'].split(',')}
        for distro in ('humble', 'jazzy'):
            ports = slots.ports_for(1, distro)
            self.assertFalse({ports.ros_domain, ports.proof_domain} & domains, distro)
            self.assertFalse({ports.api, ports.proof, ports.scene} & tcp, distro)


if __name__ == '__main__':
    unittest.main()
