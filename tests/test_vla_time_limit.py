"""vla_bin fails by default when a real run only reaches its time limit; require_done=False, a dry run and stop=False succeed."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import unittest

from test_vla_bin import run

MESSAGE = 'time limit reached, not confirmed done'


class TimeLimit(unittest.TestCase):
    def test_a_real_run_that_reaches_the_limit_fails_by_default(self):
        result, _, io = run(seconds=1.0)
        self.assertFalse(result['isdone'], result['msg'])
        self.assertIn(MESSAGE, result['msg'])
        self.assertEqual(io.holds, 1)  # the arms are still commanded to hold

    def test_require_done_false_keeps_the_success(self):
        result, _, _ = run(seconds=1.0, require_done=False)
        self.assertTrue(result['isdone'], result['msg'])
        self.assertIn('not seen done', result['msg'])

    def test_a_dry_run_and_stop_false_still_succeed(self):
        for options in ({'execute': False}, {'stop': False}):
            with self.subTest(**options):
                result, _, _ = run(seconds=1.0, **options)
                self.assertTrue(result['isdone'], result['msg'])


if __name__ == '__main__':
    unittest.main()
