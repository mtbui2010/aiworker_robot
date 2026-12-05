"""find and pick take their result shape and stop checks, and the tests their tools, from robot_body."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helpers next to the tests, also under -m unittest
from body_needed import needs_body  # noqa: E402


@needs_body
class OneShapeAndOneStopCheck(unittest.TestCase):
    def test_find_uses_the_shared_names_shape_and_stop_check(self):
        from robot_body.skill import find, stop

        from aiworker_robot.skills import _vision
        from aiworker_robot.skills import find as skill
        self.assertIs(skill.asked_names, find.asked_names)
        self.assertIs(_vision.found, find.found)
        self.assertIs(_vision.stop_if_cancelled, stop.stop_if_cancelled)

    def test_pick_uses_the_shared_stop_codes(self):
        from robot_body.skill import stop

        from aiworker_robot.skills import pick
        self.assertIs(pick.MAY_MOVE_ON_CODES, stop.MAY_MOVE_ON_CODES)
        self.assertIs(pick.STOP_CODES, stop.STOP_CODES)

    def test_a_cancelled_look_ends_with_the_robots_own_error(self):
        from aiworker_robot.skills import _vision
        with mock.patch.object(_vision, 'cancel_requested', lambda: True), \
                self.assertRaises(_vision.VisionError) as raised:
            _vision._stop_if_cancelled()
        self.assertEqual((str(raised.exception), raised.exception.code), ('cancelled', 'cancelled'))


@needs_body
class SharedTestTools(unittest.TestCase):
    def test_the_golden_harness_and_the_smoke_helpers_are_robot_bodys(self):
        from robot_body.testing import golden, live

        import live_smoke
        import skill_golden
        self.assertIs(skill_golden.shared, golden)
        self.assertIs(live_smoke.live, live)


if __name__ == '__main__':
    unittest.main()
