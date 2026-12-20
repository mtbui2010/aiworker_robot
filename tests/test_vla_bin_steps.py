"""vla_bin `steps`: run only the first N actions of every chunk, so the policy looks at the cameras again sooner (default: off)."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import unittest

from aiworker_robot.skills import vla_bin
from test_vla_bin import run


class StepsOption(unittest.TestCase):
    def test_default_asks_the_policy_less_often_than_a_short_chunk_option(self):
        _, long_client, _ = run(seconds=1.0)
        _, short_client, _ = run(seconds=1.0, steps=2)
        self.assertGreater(len(short_client.asked), len(long_client.asked))

    def test_default_is_unchanged_and_off(self):
        self.assertIsNone(vla_bin._steps(None))

    def test_a_valid_count_is_returned_as_an_int(self):
        self.assertEqual(vla_bin._steps('10'), 10)

    def test_zero_a_negative_and_text_are_refused(self):
        for bad in (0, -3, 'abc', 101):
            with self.subTest(bad=bad), self.assertRaises(vla_bin.SkillError):
                vla_bin._steps(bad)


if __name__ == '__main__':
    unittest.main()
