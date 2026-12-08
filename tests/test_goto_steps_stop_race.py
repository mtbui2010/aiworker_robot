"""Job RV1 item 2: a Stop that lands between the stepper's /safety read and the next accepted step is not lost.

The stepper used to compare /safety `stops` with the `stops` of the LATEST step. The service stamps a step with the count it has
when that step begins, so a Stop that came after the /safety read was already inside the next step's stamp, and the next
/safety read matched it: the move went on up to BUDGET_S. The baseline is now the count of the FIRST step, kept for the move.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import unittest

from aiworker_robot.skills import _stepper
from test_goto_steps import ClippingClient


class StopLandsAfterTheSafetyRead(ClippingClient):
    """A service whose Stop button is pressed right after the stepper reads /safety (`press_after` = which read)."""

    def __init__(self, press_after, **kwargs):
        super().__init__({'a': 0.0}, **kwargs)
        self.stops, self.reads, self.press_after = 0, 0, press_after

    def fetch(self, path, body=None, keys=()):
        self.reads += 1
        seen = {'armed': True, 'stops': self.stops}  # what this read answers
        if self.reads == self.press_after:
            self.stops += 1  # the Stop lands after the answer, before the next step is accepted
        return seen

    def move_joints(self, targets, speed_scale=1.0):
        out = super().move_joints(targets, speed_scale)
        if out.get('clipped'):
            out['stops'] = self.stops  # the service stamps a step with its count at the moment it answers
        return out


class StopRace(unittest.TestCase):
    def test_a_stop_after_the_safety_read_ends_the_move_at_the_next_read(self):
        client = StopLandsAfterTheSafetyRead(press_after=1)
        out = _stepper.go_joints(client, {'a': 0.9})  # nine steps without a Stop
        self.assertEqual((out['success'], out['status']), (False, 'canceled'))
        self.assertLessEqual(len(client.calls), 3)  # the step after the read, then the read that sees the count moved

    def test_a_stop_late_in_the_move_still_ends_it(self):
        client = StopLandsAfterTheSafetyRead(press_after=4)
        out = _stepper.go_joints(client, {'a': 0.9})
        self.assertEqual(out['status'], 'canceled')
        self.assertLessEqual(len(client.calls), 6)

    def test_no_stop_no_change(self):
        client = StopLandsAfterTheSafetyRead(press_after=99)
        self.assertTrue(_stepper.go_joints(client, {'a': 0.5})['success'])
        self.assertEqual(len(client.calls), 5)


if __name__ == '__main__':
    unittest.main()
