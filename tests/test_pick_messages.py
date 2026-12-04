"""robot_agent reads the failure code off the message text: the pick / place failures must classify as what they are."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import unittest

from fake_arm import CLOSED_RAD, HOLD_RAD, FakeArm

from aiworker_robot.skills.pick import pick, place

try:
    from robot_agent.contract.failures import classify_legacy_failure
except ImportError:  # system python has no robot_agent: these tests skip
    classify_legacy_failure = None


@unittest.skipUnless(classify_legacy_failure, 'needs robot_agent (python of env sym)')
class FailureCodeTest(unittest.TestCase):
    def setUp(self):
        self.robot = FakeArm({'pick_cube': [0.68, 0.22, 0.74], 'pick_load': [0.78, 0.15, 0.86]}).install(self)

    def code(self, result):
        self.assertFalse(result['isdone'], result)
        return classify_legacy_failure(result['msg']).name

    def test_absent_object(self):
        self.assertEqual(self.code(pick(inputs='banana')), 'ABSENT')

    def test_unreachable_object(self):
        self.robot.fail = lambda c: 'IK failed' if c[0] == 'movel' else None
        self.assertEqual(self.code(pick(inputs='cube')), 'UNREACHABLE')

    def test_missed_grasp_and_too_wide_object(self):
        self.robot.close_stops_at = CLOSED_RAD
        self.assertEqual(self.code(pick(inputs='cube')), 'GRASP_FAILED')
        self.assertEqual(self.code(pick(inputs='load')), 'GRASP_FAILED')

    def test_place_with_an_empty_hand(self):
        self.assertEqual(self.code(place(inputs='0.7,0.1,0.8')), 'GRASP_FAILED')

    def test_object_lost_on_the_way(self):
        self.robot.gripper['left'] = HOLD_RAD

        def slip(call):
            if call[0] == 'movel':
                self.robot.gripper['left'] = CLOSED_RAD
        self.robot.on_call = slip
        self.assertEqual(self.code(place(inputs='0.7,0.1,0.8')), 'DROPPED')


if __name__ == '__main__':
    unittest.main()
