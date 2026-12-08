"""Job RV1 item 5: `make run` on the real robot starts with robot_body main, which has no fact_tree_dict (robot_body ros-all has).

The start path must say so in one sentence and exit non-zero, with no traceback.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import contextlib
import io
import sys
import types
import unittest
from unittest import mock

from aiworker_robot import profile
from aiworker_robot.real import __main__ as real_main

WORDS = 'robot_body is too old: needs robot_body.profile.schema.fact_tree_dict (merge robot_body ros-all)'


def old_schema():
    """A robot_body.profile.schema module without fact_tree_dict: `from ... import fact_tree_dict` is an ImportError."""
    return types.ModuleType('robot_body.profile.schema')


class OldRobotBody(unittest.TestCase):
    def start(self):
        out = io.StringIO()
        with mock.patch.dict(sys.modules, {'robot_body.profile.schema': old_schema()}), contextlib.redirect_stdout(out):
            code = real_main.main(['--port', '0', '--link', 'fake'])
        return code, out.getvalue()

    def test_the_start_says_what_to_do_and_exits_non_zero(self):
        code, said = self.start()
        self.assertNotEqual(code, 0)
        self.assertIn(WORDS, said)

    def test_no_service_is_built_before_the_check(self):
        with mock.patch.object(real_main, 'build') as build:
            self.start()
        build.assert_not_called()

    def test_the_profile_reader_gives_the_same_sentence(self):
        with mock.patch.dict(sys.modules, {'robot_body.profile.schema': old_schema()}):
            with self.assertRaises(profile.ProfileError) as caught:
                profile.require_fact_tree_dict()
        self.assertEqual(str(caught.exception), WORDS)

    def test_a_robot_body_that_has_it_starts_as_before(self):
        self.assertTrue(callable(profile.require_fact_tree_dict()))


if __name__ == '__main__':
    unittest.main()
