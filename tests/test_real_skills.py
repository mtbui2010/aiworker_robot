"""robot_arm, robot_disarm, robot_stop, robot_safety: the skills of the safety layer of the real service."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import importlib
import os
import unittest

from real_fixture import RealServiceTest

from aiworker_robot.configs.skills_config import SKILL_CONFIGS
from aiworker_robot.skills import robot_safety

NAMES = ('robot_arm', 'robot_disarm', 'robot_stop', 'robot_safety')


class Registered(unittest.TestCase):
    def test_the_four_skills_are_registered_and_callable(self):
        for name in NAMES:
            module, func = SKILL_CONFIGS[name]
            self.assertTrue(callable(getattr(importlib.import_module(module), func)), name)

    def test_the_manifest_declares_them(self):
        import yaml  # noqa: PLC0415
        from aiworker_robot.configs import skills_config  # noqa: PLC0415
        path = os.path.join(os.path.dirname(skills_config.__file__), 'manifest.yaml')
        with open(path, encoding='utf-8') as handle:
            declared = {spec['name'] for spec in yaml.safe_load(handle)['skills']}
        self.assertTrue(set(NAMES) <= declared, set(NAMES) - declared)


class Skills(RealServiceTest):
    def test_robot_arm_arms_and_robot_disarm_disarms(self):
        out = robot_safety.robot_arm()
        self.assertTrue(out['isdone'], out)
        self.assertTrue(self.api.safety()['armed'])
        out = robot_safety.robot_disarm()
        self.assertTrue(out['isdone'], out)
        self.assertFalse(self.api.safety()['armed'])

    def test_robot_arm_says_why_it_refuses(self):
        self.link.freeze()
        self.link.advance(2.0)
        out = robot_safety.robot_arm()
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
