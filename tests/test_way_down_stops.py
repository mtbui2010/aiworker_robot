"""A failed move on the way down: only a refusal or "blocked" lets pick / place command more motion."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import unittest

from fake_arm import HOLD_RAD, OPEN_RAD, FakeArm

from aiworker_robot.skills.pick import pick, place

CUBE = [0.68, 0.22, 0.74]
PICK_ABOVE_Z, PICK_DOWN_Z = 0.84, 0.74
PLACE_ABOVE_Z, PLACE_DOWN_Z = 0.91, 0.81
# not healthy, or (busy, unsupported) another command has the arm / moving cannot help
NO_MORE_MOTION = ('hw_fault', 'timeout', 'estop', 'cancelled', 'software', 'unknown', 'busy', 'unsupported')
MOVES_ON = ('blocked', 'unreachable')


class CodedArm(FakeArm):
    """A fake arm whose failures carry a code, as the real motion skills do."""

    code_of = staticmethod(lambda call: None)  # call -> failure code, or None to succeed

    def _run(self, call):
        code = self.code_of(call)
        if not code:
            return super()._run(call)
        self.calls.append(call)
        return {'isdone': False, 'code': code, 'msg': 'the move answered %s' % code}


def line_to(height, code):
    """Every straight line to `height` fails with `code`."""
    return lambda call: code if call[0] == 'movel' and call[2][2] == height else None


class WayDownCase(unittest.TestCase):
    def setUp(self):
        self.robot = CodedArm({'pick_cube': CUBE}).install(self)

    def heights(self):
        return [c[2][2] for c in self.robot.motions if c[0] == 'movel']

    def left_there(self, out, code, heights):
        """The skill ended with `code`, its last motion is the failed line, and it says where the arm is."""
        self.assertFalse(out['isdone'], out)
        self.assertEqual(out['code'], code, out)
        self.assertEqual(self.heights(), heights, code)
        self.assertEqual(self.robot.motions[-1][0], 'movel', code)
        self.assertIn('no further motion commanded', out['msg'])
        self.assertIn('arm was left', out['msg'])


class PickWayDownTest(WayDownCase):
    def test_an_unhealthy_way_down_moves_nothing_more(self):
        for code in NO_MORE_MOTION:
            with self.subTest(code=code):
                del self.robot.calls[:]
                self.robot.code_of = line_to(PICK_DOWN_Z, code)
                self.left_there(pick(inputs='cube'), code, [PICK_ABOVE_Z, PICK_DOWN_Z])

    def test_an_unhealthy_move_above_the_object_moves_nothing_more(self):
        for code in NO_MORE_MOTION:
            with self.subTest(code=code):
                del self.robot.calls[:]
                self.robot.code_of = line_to(PICK_ABOVE_Z, code)
                self.left_there(pick(inputs='cube'), code, [PICK_ABOVE_Z])

    def test_a_blocked_or_refused_way_down_goes_back_up_and_tries_the_next_tilt(self):
        for code in MOVES_ON:
            with self.subTest(code=code):
                del self.robot.calls[:]
                self.robot.gripper['left'] = OPEN_RAD  # the pick before left the cube in the hand
                self.robot.code_of = lambda c, code=code: (
                    code if c[0] == 'movel' and c[2][2] == PICK_DOWN_Z and c[2][4] == 0 else None)
                pick(inputs='cube', trials=1)
                self.assertEqual(self.heights()[:4], [PICK_ABOVE_Z, PICK_DOWN_Z, PICK_ABOVE_Z, PICK_ABOVE_Z])


class PlaceWayDownTest(WayDownCase):
    def setUp(self):
        super().setUp()
        self.robot.gripper['left'] = HOLD_RAD  # the left arm holds something

    def place(self):
        return place(inputs='cube>>0.7,0.1,0.8')

    def test_an_unhealthy_way_down_moves_nothing_more(self):
        for code in NO_MORE_MOTION:
            with self.subTest(code=code):
                del self.robot.calls[:]
                self.robot.code_of = line_to(PLACE_DOWN_Z, code)
                out = self.place()
                self.left_there(out, code, [PLACE_ABOVE_Z, PLACE_DOWN_Z])
                self.assertIn('still holding', out['msg'])

    def test_an_unhealthy_move_above_the_target_says_where_the_arm_is(self):
        for code in NO_MORE_MOTION:
            with self.subTest(code=code):
                del self.robot.calls[:]
                self.robot.code_of = line_to(PLACE_ABOVE_Z, code)
                self.left_there(self.place(), code, [PLACE_ABOVE_Z])

    def test_a_blocked_or_refused_way_down_goes_back_up(self):
        for code in MOVES_ON:
            with self.subTest(code=code):
                del self.robot.calls[:]
                self.robot.code_of = line_to(PLACE_DOWN_Z, code)
                self.assertEqual(self.place()['code'], code)
                self.assertEqual(self.heights(), [PLACE_ABOVE_Z, PLACE_DOWN_Z, PLACE_ABOVE_Z])

    def test_a_way_back_up_that_fails_is_reported_with_its_code(self):
        def stopped_on_the_way_back(call):
            lines = [c for c in self.robot.calls if c[0] == 'movel']  # the lines before this one
            if call[0] == 'movel' and call[2][2] == PLACE_DOWN_Z:
                return 'blocked'
            return 'estop' if call[0] == 'movel' and len(lines) == 2 else None
        self.robot.code_of = stopped_on_the_way_back
        out = self.place()
        self.assertEqual(out['code'], 'estop', out)
        self.assertIn('could not get back above', out['msg'])
        self.assertIn('still holding', out['msg'])


if __name__ == '__main__':
    unittest.main()
