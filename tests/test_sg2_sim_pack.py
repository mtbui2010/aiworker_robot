"""The SG2 in the sim runs the same service as the robot, so its dashboard has the same safety skills (Arm, Disarm, Stop, Status).

`ROBOT=ffw_sg2` (not AIWORKER_REAL_ROBOT: that is the real robot's switch and means site sg2_yujin) lists robot_arm,
robot_disarm, robot_stop and robot_safety in the skill table and the manifest; the BG2 sim's pack stays what it was.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import importlib
import os
import unittest
from unittest import mock

from aiworker_robot import site
from aiworker_robot.configs import real_pack, skills_config

SAFETY = {'robot_arm', 'robot_disarm', 'robot_stop', 'robot_safety'}


def table_with(env):
    """The skill table robot_agent reads for a process that has `env` (only the variables given)."""
    with mock.patch.dict(os.environ, env, clear=False):
        for name in (set(os.environ) & {real_pack.REAL_ENV, 'ROBOT'}) - set(env):
            del os.environ[name]
        table = set(importlib.reload(skills_config).SKILL_CONFIGS)
    importlib.reload(skills_config)  # back to the table of the unchanged environment
    return table


class SafetySkillsOfTheSg2Sim(unittest.TestCase):
    def test_the_sg2_sim_variants_list_the_four_safety_skills(self):
        for variant in site.SG2_SIM_ROBOTS:
            with self.subTest(robot=variant):
                self.assertTrue(SAFETY <= table_with({'ROBOT': variant}))

    def test_the_bg2_sim_does_not(self):
        self.assertFalse(SAFETY & table_with({'ROBOT': 'ffw_bg2'}))
        self.assertFalse(SAFETY & table_with({}))

    def test_the_real_robot_still_does(self):
        self.assertTrue(SAFETY <= table_with({real_pack.REAL_ENV: '1'}))

    def test_the_manifest_declares_the_three_planner_skills_for_the_sg2_sim_only(self):
        sg2 = {skill['name'] for skill in real_pack.manifest_data({'ROBOT': 'ffw_sg2'})['skills']}
        bg2 = {skill['name'] for skill in real_pack.manifest_data({'ROBOT': 'ffw_bg2'})['skills']}
        self.assertTrue({'robot_disarm', 'robot_stop', 'robot_safety'} <= sg2)
        self.assertFalse(SAFETY & bg2)
        self.assertNotIn('robot_arm', sg2)  # arming stays the operator's: in no manifest

    def test_the_sg2_sim_is_not_the_real_robot(self):
        self.assertFalse(real_pack.real_mode({'ROBOT': 'ffw_sg2'}))  # the real switch is its own variable
        self.assertFalse(site.is_real_robot({'ROBOT': 'ffw_sg2'}))


if __name__ == '__main__':
    unittest.main()
