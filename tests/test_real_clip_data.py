"""A clipped reply of the real service says where the move started and how many stops it had seen when it took the command (job B1).

The skills that split a long move into steps need both: the start, to say how far a stopped move got, and the stop count, to see
a Stop pressed between two steps. They are in the reply's `data`, next to `clipped`; a reply that was not clipped has neither.
Nothing here can reach a robot.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import unittest

from real_fixture import RealServiceTest


class ClippedReplyData(RealServiceTest):
    def setUp(self):
        super().setUp()
        self.assertTrue(self.api.arm()['success'])

    def test_a_clipped_joint_move_names_its_start_and_the_stop_count(self):
        self.link.positions['arm_l_joint1'] = 0.25
        result = self.api.command('joints', 'move', {'targets': {'arm_l_joint1': 0.75, 'arm_l_joint2': 0.0}})
        self.assertEqual((result.status, result.data['clipped']), ('aborted', True))
        self.assertEqual(result.data['start'], {'arm_l_joint1': 0.25, 'arm_l_joint2': 0.0})
        self.assertEqual(result.data['stops'], 0)

    def test_the_stop_count_counts_every_stop(self):
        self.api.stop()
        self.api.stop()
        result = self.api.command('joints', 'move', {'targets': {'arm_l_joint1': 0.75}})
        self.assertEqual(result.data['stops'], 2)

    def test_a_clipped_gripper_move_names_its_start_width(self):
        before = self.api.state()['gripper']['left']['width']
        result = self.api.command('gripper', 'move', {'name': 'left', 'width': 0.0})  # a whole close: more than one step
        self.assertEqual(result.status, 'aborted')
        self.assertAlmostEqual(result.data['start']['left'], before)
        self.assertEqual(result.data['stops'], 0)

    def test_a_move_that_was_not_clipped_has_no_extra_data(self):
        result = self.api.command('joints', 'move', {'targets': {'arm_l_joint1': 0.05}})
        self.assertEqual((result.status, result.data), ('succeeded', {}))


if __name__ == '__main__':
    unittest.main()
