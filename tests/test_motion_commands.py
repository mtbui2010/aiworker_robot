"""The provider reports what resting joints were commanded to, and leaves no goal running after a stalled move."""
import sys
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helpers next to the tests, also under -m unittest
import test_motion_provider as fakes  # noqa: E402  (fake world and chain; it also sets the import paths)
from body_needed import needs_body  # noqa: E402

GRIPPER = 'gripper_l_joint1'


@needs_body
class CommandsTest(unittest.TestCase):
    def setUp(self):
        import motion_provider
        from robot_body.profile import load_profile
        self.module = motion_provider
        self.profile = load_profile(fakes.PROFILE)
        self.world = fakes.FakeWorld(self.profile.names())
        self.stop = threading.Event()
        self.threads = []
        self.addCleanup(self._end)

    def provider(self, **options):
        chains = {arm: fakes.FakeChain(joints) for arm, joints in fakes.XYZ.items()}
        support = {arm: ('lift_joint',) for arm in fakes.XYZ}
        return self.module.MotionProvider(self.profile, chains, support, self.module.MotionSettings(),
                                          self.world.read, self.world.write, stall_s=0.3, **options)

    def commanded_provider(self):
        return self.provider(read_commands=lambda: dict(self.world.ctrl))

    def _physics(self, provider, slow):
        while not self.stop.is_set():
            provider.tick(fakes.DT)
            time.sleep(slow)

    def _start(self, provider, slow=0.0005):
        self.threads.append(threading.Thread(target=self._physics, args=(provider, slow), daemon=True))
        self.threads[-1].start()

    def _end(self):
        self.stop.set()
        for thread in self.threads:
            thread.join(timeout=5)

    def test_without_a_way_to_read_commands_none_are_claimed(self):
        self.assertIsNone(self.provider().joint_commands())

    def test_a_blocked_close_keeps_its_command_and_its_real_position(self):
        provider = self.commanded_provider()
        self.world.blocked[GRIPPER] = 0.5
        self._start(provider)
        provider.move_joints({GRIPPER: 1.0}, 1.0)
        self.assertEqual((provider.joint_state()[GRIPPER], provider.joint_commands()[GRIPPER]), (0.5, 1.0))

    def test_a_joint_a_move_is_using_has_no_command_yet(self):
        provider = self.commanded_provider()
        self._start(provider, slow=0.01)
        mover = threading.Thread(target=provider.move_joints, args=({GRIPPER: 1.0}, 1.0), daemon=True)
        mover.start()
        deadline = time.time() + 5
        while self.world.ctrl[GRIPPER] == 0.0 and time.time() < deadline:
            time.sleep(0.005)
        during = provider.joint_commands()
        mover.join(timeout=20)
        self.assertNotIn(GRIPPER, during)
        self.assertIn('head_joint1', during)
        self.assertEqual(provider.joint_commands()[GRIPPER], 1.0)

    def test_a_stalled_move_cancels_every_goal_before_it_lets_the_joints_go(self):
        provider = self.provider()  # nothing ticks: the physics is stuck
        goals = []
        for manager in (provider._turns, provider._lift):
            def keep(*args, submit=manager.submit):
                goals.append(submit(*args))
                return goals[-1]
            manager.submit = keep
        out = provider.move_joints({'head_joint1': 0.3, 'lift_joint': -0.1}, 1.0)
        self.assertFalse(out['success'], out)
        self.assertEqual([goal.state for goal in goals], ['canceled', 'canceled'])
        for _ in range(500):  # the physics comes back: only the holds may be written
            provider.tick(fakes.DT)
        self.assertEqual((self.world.ctrl['head_joint1'], self.world.ctrl['lift_joint']), (0.0, 0.0))


if __name__ == '__main__':
    unittest.main()
