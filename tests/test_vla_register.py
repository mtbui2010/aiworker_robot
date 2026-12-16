"""`vla_bin` is in the skill table of the REAL robot only (its agent runs where rclpy is), and in no manifest."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import importlib
import os
import unittest
from unittest import mock

from aiworker_robot.configs import real_pack, skills_config


def table(**env):
    """SKILL_CONFIGS as a process with this environment builds it (the table is made when the module is imported)."""
    with mock.patch.dict(os.environ, env, clear=True):
        importlib.reload(skills_config)
        return dict(skills_config.SKILL_CONFIGS)


class Register(unittest.TestCase):
    def tearDown(self):
        importlib.reload(skills_config)  # leave the module as the next test expects it

    def test_the_real_robot_has_vla_bin_and_it_is_callable(self):
        configs = table(AIWORKER_REAL_ROBOT='1')
        module, func = configs['vla_bin']
        self.assertTrue(callable(getattr(importlib.import_module(module), func)))

    def test_the_sim_and_a_bare_process_do_not_have_it(self):
        self.assertNotIn('vla_bin', table())
        self.assertNotIn('vla_bin', table(ROBOT='ffw_sg2'))

    def test_it_is_not_in_the_manifest_of_the_planners(self):
        data = real_pack.manifest_data({'AIWORKER_REAL_ROBOT': '1'})
        self.assertNotIn('vla_bin', str(data['skills']).replace('vla_bin_', ''))

    def test_it_is_named_in_the_pack_table_like_the_arm_button_skill(self):
        self.assertEqual(real_pack.VLA_SKILL_CONFIGS, {'vla_bin': ('aiworker_robot.skills.vla_bin', 'vla_bin')})


if __name__ == '__main__':
    unittest.main()
