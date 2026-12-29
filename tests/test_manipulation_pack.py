"""The motion and pick/place skills as robot_agent sees them: registered, declared, and verifiable by the core."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import importlib
import unittest
from pathlib import Path

from fake_arm import HOLD_RAD, FakeArm

from aiworker_robot.configs import sage_namemap
from aiworker_robot.configs.skills_config import SKILL_CONFIGS
from aiworker_robot.skills.pick import grasp_succeed

PKG_DIR = Path(__file__).resolve().parents[1] / 'aiworker_robot'
# the skills a planner may use: registered AND declared in the manifest
SKILLS = {'scene_info', 'look', 'arm_joints', 'arm_pose', 'movej', 'movel', 'movet', 'grip', 'grip_state', 'lift',
          'dlift', 'lift_state', 'moveh', 'head_state', 'init_arm', 'move_to', 'find', 'pick', 'place',
          'grasp_succeed'}
# run by a person only (dashboard, typed plan): registered, in no manifest
OPERATOR_SKILLS = {'move_base', 'navigate_to', 'robot_arm', 'robot_disarm', 'robot_safety', 'robot_stop',
                   'vla_bin', 'vla_bin_mix', 'vla_review'}
try:
    import robot_agent  # noqa: F401
    HAVE_ROBOT_AGENT = True
except ImportError:  # system python has no robot_agent: those tests skip
    HAVE_ROBOT_AGENT = False


class SkillTable(unittest.TestCase):
    def test_every_skill_is_registered_and_callable(self):
        self.assertEqual(set(SKILL_CONFIGS), SKILLS | OPERATOR_SKILLS)
        for name, (module, func) in SKILL_CONFIGS.items():
            self.assertTrue(callable(getattr(importlib.import_module(module), func)), name)

    def test_the_plan_actions_name_the_skills(self):
        for action, skill in (('Find', 'find'), ('Pick', 'pick'), ('Place', 'place'), ('Verify', 'grasp_succeed')):
            self.assertEqual(sage_namemap.SKILL_MAP[action], skill)
            self.assertIn(action, sage_namemap.SUPPORTED_ACTIONS)


class VerifyWithoutAnArm(unittest.TestCase):
    """robot_agent runs a sensor verify skill with no parameters: it must see either hand."""

    def setUp(self):
        self.robot = FakeArm().install(self)

    def test_a_right_hand_that_holds_is_seen(self):
        self.robot.gripper['right'] = HOLD_RAD
        out = grasp_succeed()
        self.assertEqual((out['isdone'], out['arm']), (True, 'right'), out)

    def test_two_empty_hands_are_empty(self):
        out = grasp_succeed()
        self.assertFalse(out['isdone'], out)
        self.assertIn('empty', out['msg'])


@unittest.skipUnless(HAVE_ROBOT_AGENT, 'needs robot_agent (python of env sym)')
class Manifest(unittest.TestCase):
    def setUp(self):
        from robot_agent.contract import Manifest as Contract
        self.manifest = Contract.from_yaml(PKG_DIR / 'configs' / 'manifest.yaml')

    def test_the_manifest_declares_every_registered_skill(self):
        self.assertEqual({s.name for s in self.manifest.skills}, SKILLS)

    def test_check_manifest_has_no_errors_or_warnings(self):
        from robot_agent.contract.check_manifest import check
        report = check(PKG_DIR)
        self.assertEqual((report.errors, report.warnings), ([], []), report.format())

    def test_pick_and_place_are_verified_by_the_gripper(self):
        for name, expected in (('pick', True), ('place', False)):
            spec = next(s for s in self.manifest.skills if s.name == name)
            sensors = [(v.skill, v.expected) for v in spec.verify if v.kind == 'sensor']
            self.assertEqual(sensors, [('grasp_succeed', expected)], name)


if __name__ == '__main__':
    unittest.main()
