"""body_needed: a missing robot_body skips with one message, or fails under REQUIRE_ROBOT_BODY=1."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import unittest

import body_needed

NOWHERE = {"ROBOT_BODY_DIR": "/nonexistent/robot_body"}


class Sample(unittest.TestCase):
    def test_one(self):
        pass

    def test_two(self):
        pass


class BodyNeeded(unittest.TestCase):
    def run_class(self, cls):
        return unittest.TextTestRunner(stream=open("/dev/null", "w")).run(unittest.defaultTestLoader.loadTestsFromTestCase(cls))

    def fresh(self):
        """A new copy of Sample so one decorator test cannot change another's class."""
        return type("Sample", (unittest.TestCase,), {"test_one": lambda self: None, "test_two": lambda self: None})

    def test_missing_body_skips_with_the_message(self):
        result = self.run_class(body_needed.needs_body(self.fresh(), env=NOWHERE))
        self.assertEqual((len(result.skipped), len(result.failures), result.testsRun), (2, 0, 2))
        self.assertIn("ROBOT_BODY_DIR", result.skipped[0][1])

    def test_missing_body_fails_when_required(self):
        result = self.run_class(body_needed.needs_body(self.fresh(), env=dict(NOWHERE, REQUIRE_ROBOT_BODY="1")))
        self.assertEqual((len(result.skipped), len(result.failures)), (0, 2))
        self.assertIn("ROBOT_BODY_DIR", result.failures[0][1])

    def test_a_folder_without_the_fragment_is_not_robot_body(self):
        self.assertIsNone(body_needed.body_folder({"ROBOT_BODY_DIR": str(body_needed.ROOT)}))  # this repo has no mk/robot.mk

    def test_present_body_changes_nothing(self):
        folder = body_needed.body_folder()
        if folder is None:
            self.skipTest(body_needed.HELP)
        self.assertIs(body_needed.needs_body(Sample, env={"ROBOT_BODY_DIR": str(folder)}), Sample)


if __name__ == "__main__":
    unittest.main()
