"""The agent's Stop button reaches a running service command: the motion client sends POST /cancel."""
import threading
import unittest
from unittest import mock

from aiworker_robot.skills import arm  # noqa: F401  (first: the helper modules import each other)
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


if __name__ == '__main__':
    unittest.main()
