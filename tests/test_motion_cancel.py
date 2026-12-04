"""The agent's Stop button reaches a running service command: the motion client sends POST /cancel."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import threading
import unittest
from unittest import mock

from aiworker_robot.skills import _motion_client

CANCELED = {'ok': False, 'status': 'canceled', 'code': 'cancelled', 'msg': 'canceled', 'final': {}, 'data': {}}


class StopReachesTheService(unittest.TestCase):
    def test_a_cancelled_run_cancels_the_command_and_reports_the_service_answer(self):
        canceled, sent = threading.Event(), []

        def request(client, path, body=None, timeout=None):
            sent.append(path)
            if path == '/cancel':
                canceled.set()
                return dict(CANCELED, ok=True, status='succeeded', code='')
            self.assertTrue(canceled.wait(5), 'no /cancel while the command ran')
            return CANCELED

        with mock.patch.object(_motion_client.MotionClient, '_request', request), \
                mock.patch.object(_motion_client, 'cancel_requested', lambda: True):
            reply = _motion_client.MotionClient('http://127.0.0.1:1').move_joints({'lift_joint': 0.0})
        self.assertEqual((reply['status'], reply['success']), ('canceled', False))
        self.assertEqual(sorted(sent), ['/cancel', '/command'])

    def test_an_errored_command_is_still_a_motion_error(self):
        def request(client, path, body=None, timeout=None):
            raise _motion_client.MotionError('down')

        with mock.patch.object(_motion_client.MotionClient, '_request', request):
            with self.assertRaises(_motion_client.MotionError):
                _motion_client.MotionClient('http://127.0.0.1:1').move_joints({'lift_joint': 0.0})


class NothingIsSentWhileStopped(unittest.TestCase):
    """The agent's emergency stop or Cancel from before the command: no POST /command at all."""

    def setUp(self):
        from robot_agent.core import estop, run_control
        self.estop, self.run_control, self.sent = estop, run_control, []

        def forget():
            estop.reset()
            run_control.begin_run(None)

        forget()
        self.addCleanup(forget)

    def move(self):
        def request(client, path, body=None, timeout=None):
            self.sent.append(path)
            return {'ok': True, 'status': 'succeeded', 'code': '', 'msg': '', 'final': {}, 'data': {}}

        with mock.patch.object(_motion_client.MotionClient, '_request', request):
            return _motion_client.MotionClient('http://127.0.0.1:1').move_joints({'lift_joint': 0.0})

    def test_a_latched_emergency_stop_refuses_the_command(self):
        self.estop.press(None)
        self.run_control.begin_run(None)  # the latch alone, without the cancel that came with the press
        reply = self.move()
        self.assertEqual((reply['success'], reply['status'], reply['code']), (False, 'estopped', 'estop'))
        self.assertEqual(self.sent, [])

    def test_a_cancelled_run_sends_no_further_command(self):
        self.run_control.request_cancel(None)
        reply = self.move()
        self.assertEqual((reply['success'], reply['status'], reply['code']), (False, 'canceled', 'cancelled'))
        self.assertEqual(self.sent, [])

    def test_without_a_stop_the_command_goes_out(self):
        self.assertTrue(self.move()['success'])
        self.assertEqual(self.sent, ['/command'])


if __name__ == '__main__':
    unittest.main()
