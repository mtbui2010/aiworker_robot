"""A Stop that lands between a skill's /safety read and its next step cancels that step (the `after_stops` token).

The skill's step carries the stop count the move began at; the service compares it under the lock that stamps the step.
Nothing here can reach a robot (FakeLink).
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import unittest

from real_fixture import RealServiceTest

from aiworker_robot.skills import _stepper
from aiworker_robot.skills._motion_client import MotionClient

JOINT = 'arm_l_joint1'


class StopToken(RealServiceTest):
    def setUp(self):
        super().setUp()
        self.client = MotionClient()
        self.assertTrue(self.api.arm()['success'])

    def move_with(self, after_stops):
        self.client.after_stops = after_stops  # what _stepper hands over after the first cut step
        try:
            return self.client.move_joints({JOINT: 0.05})
        finally:
            self.client.after_stops = None

    def test_a_step_with_the_current_count_moves(self):
        result = self.move_with(self.api.safety()['stops'])
        self.assertTrue(result['success'], result)
        self.assertEqual(len(self.link.sent), 1)

    def test_a_stop_since_the_token_cancels_the_step_and_nothing_is_sent(self):
        token = self.api.safety()['stops']
        self.api.stop()  # the Stop button lands after the skill's /safety read
        result = self.move_with(token)
        self.assertEqual((result['success'], result['status']), (False, 'canceled'), result)
        self.assertIn('Stop', result['message'])
        self.assertEqual(self.link.sent, [])

    def test_no_token_changes_nothing(self):
        self.api.stop()
        self.assertTrue(self.move_with(None)['success'])  # the first step of a move carries none

    def test_a_token_that_is_not_an_integer_is_refused(self):
        for bad in ('0', 1.5, True):
            result = self.move_with(bad)
            self.assertEqual((result['success'], result['status']), (False, 'rejected'), (bad, result))
        self.assertEqual(self.link.sent, [])

    def test_the_stepper_hands_the_token_over_and_takes_it_back(self):
        class Fake:
            """Two cut steps, the second one is refused as canceled by the service."""

            def __init__(self):
                self.seen = []

            def move_joints(self, targets, speed_scale=1.0):
                self.seen.append(getattr(self, 'after_stops', None))
                done = len(self.seen) >= 2
                return {'success': False, 'status': 'canceled' if done else 'aborted', 'message': '', 'code': '',
                        'final': {'a': 0.1 * len(self.seen)}, 'blocked': False, 'clipped': not done, 'start': {'a': 0.0},
                        'stops': 7}

            def fetch(self, path, body=None, keys=()):
                return {'stops': 7}

        client = Fake()
        _stepper.go_joints(client, {'a': 0.9})
        self.assertEqual(client.seen, [None, 7])  # the first step has no token, the next carries the first step's count
        self.assertIsNone(client.after_stops)  # taken back when the move ends


if __name__ == '__main__':
    unittest.main()
