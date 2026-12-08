"""The TELEOP group lists robot_teleop's `leader` function, so the dashboard shows the Leader arms card."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import importlib
import unittest

from aiworker_robot.configs import tasks


class TeleopEntryTest(unittest.TestCase):
    def test_the_group_lists_the_leader_function(self):
        names = [f['name'] for f in tasks.TELEOP['functions']]  # the entries the dashboard is told about
        self.assertEqual(names, ['leader', 'leader_follow'])  # TS1: the Leader follow card's function comes second

    def test_robot_agent_reads_the_first_as_the_leader_function_with_the_default_topics(self):
        from robot_agent.core import teleop
        functions = teleop._functions(tasks.TELEOP)  # robot_agent's own parsing of the group
        self.assertEqual(functions[0], {'name': 'leader', 'label': 'Leader arms',
                                        'state_topic': '/teleop/leader/state',
                                        'command_topic': '/teleop/leader/command'})

    def test_the_name_is_the_one_robot_teleop_publishes(self):
        try:
            leader_core = importlib.import_module('robot_teleop.leader_core')  # sibling repo, optional here
        except ImportError:
            self.skipTest('robot_teleop is not importable')
        self.assertEqual(tasks.TELEOP['functions'][0]['name'], leader_core.NAME)


if __name__ == '__main__':
    unittest.main()
