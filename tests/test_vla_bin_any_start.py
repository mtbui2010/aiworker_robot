"""vla_bin `any_start`: off refuses a pose outside the training starts, on lets the run start. A fake robot, no policy server."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import unittest
from unittest import mock

import numpy as np

from aiworker_robot.skills import vla_bin


class Stop(Exception):
    """Raised by the fake client's reset: the start check was passed."""


class AnyStart(unittest.TestCase):
    def run_skill(self, **given):
        client = mock.Mock()
        client.reset.side_effect = Stop
        io = mock.Mock()
        io.read_state.return_value = np.zeros(16)  # far from every training start pose
        with mock.patch.object(vla_bin, 'server', return_value=('u', 'm')), mock.patch.object(vla_bin, 'make_client', return_value=client), \
                mock.patch.object(vla_bin, '_check_policy'), mock.patch.object(vla_bin, 'robot_io', return_value=io):
            return vla_bin.vla_bin(**given)

    def test_refused_by_default_and_the_message_names_the_option(self):
        reply = self.run_skill()
        self.assertFalse(reply['isdone'])
        self.assertIn('any_start=True', reply['msg'])

    def test_any_start_gets_past_the_check(self):
        reply = self.run_skill(any_start=True)
        self.assertNotIn('start pose', reply['msg'])


if __name__ == '__main__':
    unittest.main()
