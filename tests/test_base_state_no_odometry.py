"""Job RV1 item 3: GET /base/state before the first /odom message answers 503 with a reason, not 500 (AttributeError on a None pose)."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
from unittest import mock

from test_base_service import BaseTest, http


class StateBeforeOdometry(BaseTest):
    def test_no_odometry_yet_is_a_503_that_says_so(self):
        with mock.patch.object(self.link, 'base_pose', return_value=None):  # Ros2Link says None until /odom has come
            status, body = http(self.url, '/base/state')
        self.assertEqual(status, 503, body)
        self.assertIn('odometry', str(body))

    def test_with_odometry_the_state_is_as_before(self):
        self.assertEqual(http(self.url, '/base/state')[0], 200)


if __name__ == '__main__':
    import unittest
    unittest.main()
