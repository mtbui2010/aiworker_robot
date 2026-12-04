"""After a way down that failed, pick gets back above the object before it tries another tilt."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import unittest

from fake_arm import FakeArm

from aiworker_robot.skills.pick import pick

CUBE = [0.68, 0.22, 0.74]
ABOVE_Z, DOWN_Z = 0.84, 0.74


class RetryTest(unittest.TestCase):
    def setUp(self):
        self.robot = FakeArm({'pick_cube': CUBE}).install(self)

    def lines(self):
        """(height, tilt) of every straight-line move."""
        return [(c[2][2], -c[2][4]) for c in self.robot.motions if c[0] == 'movel']

    def test_goes_back_above_before_the_next_tilt(self):
        def top_down_way_down(call):
            if call[0] == 'movel' and call[2][2] == DOWN_Z and call[2][4] == 0:
                return 'blocked'
        self.robot.fail = top_down_way_down
        self.assertTrue(pick(inputs='cube')['isdone'])
        self.assertEqual(self.lines()[:4], [(ABOVE_Z, 0), (DOWN_Z, 0), (ABOVE_Z, 0), (ABOVE_Z, 30)])

    def test_a_way_back_up_that_fails_too_stops_without_further_moves(self):
        def everything_after_the_first_line(call):
            earlier_lines = [c for c in self.robot.calls[:-1] if c[0] == 'movel']
            if call[0] == 'movel' and earlier_lines:
                return 'blocked'
        self.robot.fail = everything_after_the_first_line
        out = pick(inputs='cube')
        self.assertFalse(out['isdone'], out)
        self.assertIn('back above', out['msg'])
        self.assertEqual(self.lines(), [(ABOVE_Z, 0), (DOWN_Z, 0), (ABOVE_Z, 0)])
        self.assertEqual(self.robot.motions[-1][0], 'movel')  # no swing to the rest pose from down there


if __name__ == '__main__':
    unittest.main()
