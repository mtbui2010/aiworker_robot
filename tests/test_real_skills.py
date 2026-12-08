"""robot_arm, robot_disarm, robot_stop, robot_safety: the skills of the safety layer of the real service."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import importlib
import os
import unittest
from unittest import mock

from real_fixture import RealServiceTest

from aiworker_robot.configs import real_pack, skills_config
from aiworker_robot.skills import robot_safety

NAMES = ('robot_arm', 'robot_disarm', 'robot_stop', 'robot_safety')
PLANNER_NAMES = ('robot_disarm', 'robot_stop', 'robot_safety')  # robot_arm is the operator's: in no manifest
try:
    import robot_agent  # noqa: F401
    HAVE_ROBOT_AGENT = True
except ImportError:  # system python has no robot_agent: those tests skip
    HAVE_ROBOT_AGENT = False


class Registered(unittest.TestCase):
    """The four skills exist in real mode only (AIWORKER_REAL_ROBOT=1): the sim's pack stays what it was."""

    def test_the_sim_table_does_not_list_them(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop(real_pack.REAL_ENV, None)
            self.assertFalse(real_pack.real_mode())
            for name in NAMES:
                self.assertNotIn(name, importlib.reload(skills_config).SKILL_CONFIGS)
        importlib.reload(skills_config)  # back to the table of the unchanged environment

    def test_real_mode_lists_the_four_and_each_is_callable(self):
        with mock.patch.dict(os.environ, {real_pack.REAL_ENV: '1'}):
            table = importlib.reload(skills_config).SKILL_CONFIGS
        importlib.reload(skills_config)
        for name in NAMES:
            module, func = table[name]
            self.assertTrue(callable(getattr(importlib.import_module(module), func)), name)

    def test_the_switch_reads_1_true_and_yes_only(self):
        for value, expected in (('1', True), ('true', True), ('YES', True), ('0', False), ('', False), ('no', False)):
            self.assertIs(real_pack.real_mode({real_pack.REAL_ENV: value}), expected, value)
        self.assertFalse(real_pack.real_mode({}))

    def test_the_sim_manifest_is_unchanged_and_the_real_one_adds_the_four(self):
        sim = real_pack.manifest_data({})
        real = real_pack.manifest_data({real_pack.REAL_ENV: '1'})
        self.assertFalse(set(NAMES) & {skill['name'] for skill in sim['skills']})
        self.assertEqual({skill['name'] for skill in real['skills']} - {skill['name'] for skill in sim['skills']},
                         set(PLANNER_NAMES) | {'move_base'})  # move_base (the base, job BA1) is the one more the real pack has
        self.assertTrue({'RobotDisarm', 'RobotStop', 'RobotSafety'} <= set(real['pack']['actions']))
        self.assertNotIn('RobotArm', real['pack']['actions'])

    @unittest.skipUnless(HAVE_ROBOT_AGENT, 'needs robot_agent (python of env sym)')
    def test_robot_agent_reads_the_real_manifest_and_the_adapter_declares_the_four(self):
        from aiworker_robot.configs.adapter import Adapter  # noqa: PLC0415
        with mock.patch.dict(os.environ, {real_pack.REAL_ENV: '1'}):
            declared = {skill.name for skill in Adapter().manifest.skills}
        self.assertTrue(set(PLANNER_NAMES) <= declared, set(PLANNER_NAMES) - declared)
        self.assertNotIn('robot_arm', declared)  # arming is the operator's, never a planner step
        with mock.patch.dict(os.environ, {}):
            os.environ.pop(real_pack.REAL_ENV, None)
            self.assertFalse(set(NAMES) & {skill.name for skill in Adapter().manifest.skills})


class Skills(RealServiceTest):
    def test_robot_arm_arms_and_robot_disarm_disarms(self):
        out = robot_safety.robot_arm(by=robot_safety.OPERATOR)
        self.assertTrue(out['isdone'], out)
        self.assertTrue(self.api.safety()['armed'])
        out = robot_safety.robot_disarm()
        self.assertTrue(out['isdone'], out)
        self.assertFalse(self.api.safety()['armed'])

    def test_robot_arm_says_why_it_refuses(self):
        self.link.freeze()
        self.link.advance(2.0)
        out = robot_safety.robot_arm(by=robot_safety.OPERATOR)
        self.assertFalse(out['isdone'])
        self.assertIn('stale', out['msg'])

    def test_robot_stop_cancels_even_when_disarmed(self):
        out = robot_safety.robot_stop()
        self.assertTrue(out['isdone'], out)
        self.assertGreaterEqual(len(self.link.cancel_calls), 1)

    def test_robot_safety_reports_the_status_and_changes_nothing(self):
        out = robot_safety.robot_safety()
        self.assertTrue(out['isdone'], out)
        self.assertEqual((out['armed'], out['estopped'], out['stale'], out['link']), (False, False, False, 'ok'))
        self.assertIn('disarmed', out['msg'])
        self.assertFalse(self.api.safety()['armed'])
        self.assertEqual(self.link.sent, [])

    def test_the_skills_never_raise_when_the_service_is_down(self):
        os.environ['AIWORKER_SCENE_URL'] = 'http://127.0.0.1:1'
        for name in NAMES:
            out = getattr(robot_safety, name)()
            self.assertFalse(out['isdone'], name)
            self.assertTrue(out['msg'], name)

    def test_unknown_parameters_are_refused(self):
        self.assertFalse(robot_safety.robot_arm(speed=1)['isdone'])
