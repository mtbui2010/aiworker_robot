"""What the old /joint_states reply says the resting joints were commanded to (the evidence of a held object)."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import sys
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helpers next to the tests, also under -m unittest
import test_motion_provider as fakes  # noqa: E402  (the fake robot; it also sets the import paths)
from body_needed import needs_body  # noqa: E402

FINGER = fakes.FINGER


@needs_body
class CommandsTest(unittest.TestCase):
    def test_without_a_way_to_read_commands_none_are_claimed(self):
        provider, driver = fakes.provider(self)
        del type(driver).commands
        self.assertIsNone(provider.joint_commands())

    def test_a_joint_a_move_is_using_has_no_command_yet(self):
        provider, _ = fakes.provider(self, realtime=True)
        mover = threading.Thread(target=provider.move_joints, args=({FINGER: 1.1}, 0.5), daemon=True)
        mover.start()
        deadline = time.time() + 5
        while not provider.api.busy_parts() and time.time() < deadline:
            time.sleep(0.005)
        during = provider.joint_commands()
        mover.join(timeout=30)
        self.assertNotIn(FINGER, during)
        self.assertIn('head_joint1', during)
        self.assertAlmostEqual(provider.joint_commands()[FINGER], 1.1)


if __name__ == '__main__':
    unittest.main()
