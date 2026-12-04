"""pick says "picked" only if the object is still in the hand a moment after the lift (a heavy one slides out late)."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import unittest
from unittest import mock

from fake_arm import CLOSED_RAD, FakeArm

from aiworker_robot.skills import _grasp
from aiworker_robot.skills import pick as pick_module
from aiworker_robot.skills.pick import pick


class HoldCheck(unittest.TestCase):
    def setUp(self):
        self.robot = FakeArm({'pick_cube': [0.68, 0.22, 0.74]}).install(self)

    def test_an_object_that_slides_out_after_the_lift_is_not_reported_as_picked(self):
        waits = []

        def slips(seconds):  # the fingers close fully while pick waits
            waits.append(seconds)
            self.robot.gripper['left'] = CLOSED_RAD

        with mock.patch.object(pick_module.time, 'sleep', slips):
            out = pick(inputs='cube', trials=1)  # one attempt: one wait (more: test_pick_grasp_retry)
        self.assertFalse(out['isdone'], out)
        self.assertIn('could not grasp', out['msg'])
        self.assertEqual(waits, [_grasp.facts()['hold_check_s']])
        self.assertEqual(pick_module._held, {})

    def test_a_pick_that_never_gets_to_the_lift_does_not_wait(self):
        self.robot.fail = lambda c: 'IK: unreachable' if c[0] == 'movel' else None
        with mock.patch.object(pick_module.time, 'sleep') as sleep:
            self.assertFalse(pick(inputs='cube')['isdone'])
        sleep.assert_not_called()


if __name__ == '__main__':
    unittest.main()
