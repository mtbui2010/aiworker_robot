"""How the skills see the agent's Stop, recorded before the code that reads it moved to robot_body.

A made-up robot_agent is put into sys.modules, so each case says exactly what the agent offers.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helper next to the tests, also under -m unittest
from body_needed import needs_body  # noqa: E402

try:
    from robot_body.testing.fake_agent import estop, fake_agent, run_control
except ModuleNotFoundError as missing:
    if missing.name != 'robot_body':  # an old robot_body is a failure, not a skip
        raise  # without robot_body at all, needs_body below says so

ESTOP_REFUSAL = {'ok': False, 'status': 'estopped', 'code': 'estop',
                 'msg': 'not sent: the emergency stop is latched; clear it first', 'final': {}, 'data': {}}
CANCEL_REFUSAL = {'ok': False, 'status': 'canceled', 'code': 'cancelled', 'msg': 'not sent: cancelled',
                  'final': {}, 'data': {}}


@needs_body
class StopFlagsAsToday(unittest.TestCase):
    def setUp(self):
        from aiworker_robot.skills import _motion_client
        self.client = _motion_client

    def seen(self, modules):
        """(reason, cancel_requested, refusal) with these modules importable."""
        with mock.patch.dict(sys.modules, modules):
            flags = self.client.FLAGS
            return flags.reason(), self.client.cancel_requested(), flags.refusal()

    def test_without_robot_agent_nothing_is_stopped(self):
        self.assertEqual(self.seen({'robot_agent': None, 'robot_agent.core': None}), ('', False, None))

    def test_a_cancelled_run(self):
        self.assertEqual(self.seen(fake_agent(run_control(True), estop(False))), ('cancel', True, CANCEL_REFUSAL))

    def test_the_latch_wins_over_the_cancel(self):
        self.assertEqual(self.seen(fake_agent(run_control(True), estop(True))), ('estop', True, ESTOP_REFUSAL))
        self.assertEqual(self.seen(fake_agent(run_control(False), estop(True))), ('estop', False, ESTOP_REFUSAL))

    def test_an_agent_without_a_software_emergency_stop(self):
        self.assertEqual(self.seen(fake_agent(run_control(True))), ('cancel', True, CANCEL_REFUSAL))
        self.assertEqual(self.seen(fake_agent(run_control(False))), ('', False, None))

    def test_without_run_control_the_latch_is_not_read_either(self):
        self.assertEqual(self.seen(fake_agent(estop=estop(True))), ('', False, None))

    def test_the_agent_is_asked_at_every_call(self):
        self.assertEqual(self.seen({'robot_agent': None, 'robot_agent.core': None})[0], '')
        self.assertEqual(self.seen(fake_agent(run_control(True)))[0], 'cancel')

    def test_the_client_follows_the_module_function(self):
        with mock.patch.object(self.client, 'cancel_requested', lambda: True):
            self.assertTrue(self.client.MotionClient()._cancel_requested())

    def test_a_command_of_a_stopped_agent_is_not_sent_and_names_no_device(self):
        with mock.patch.dict(sys.modules, fake_agent(run_control(False), estop(True))), \
                mock.patch.object(self.client.MotionClient, '_request') as sent:
            reply = self.client.MotionClient().command('joints', 'move', {})
        self.assertEqual(reply, ESTOP_REFUSAL)
        sent.assert_not_called()


if __name__ == '__main__':
    unittest.main()
