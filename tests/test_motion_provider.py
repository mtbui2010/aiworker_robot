"""sim/scripts/motion_provider.py: moves succeed only when the joints and the tool really arrive, and never overlap.

A fake world stands for the simulation (joints follow their commands unless blocked) and a fake chain for the
kinematics (three joints are the tool's x, y, z), so only robot_body is needed: no mujoco.
"""
import sys
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helper next to the tests, also under -m unittest
from body_needed import body_folder, needs_body  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'sim' / 'scripts'))
if body_folder() is not None:  # without robot_body the classes below skip (needs_body)
    sys.path.insert(1, str(body_folder()))

PROFILE = ROOT / 'profile' / 'ffw_bg2.yaml'
XYZ = {'left': ['arm_l_joint1', 'arm_l_joint2', 'arm_l_joint3'],
       'right': ['arm_r_joint1', 'arm_r_joint4', 'arm_r_joint3']}  # fake: these three joints ARE x, y, z
IDENTITY = (0.0, 0.0, 0.0, 1.0)
DT = 0.01  # fake sim seconds per tick


class FakeChain:
    """x, y, z of the tool are three joint values; x above 1 is out of reach."""

    def __init__(self, joints):
        self.joints = tuple(joints)

    def within_limits(self, q):
        return dict(q)

    def forward(self, q):
        return tuple(q[name] for name in self.joints), IDENTITY

    def solve(self, q_start, pos, quat, restarts=0):
        from robot_body.kinematics import IKError
        if pos[0] > 1.0:
            raise IKError('out of reach')
        return dict(zip(self.joints, pos))


class FakeWorld:
    """Joint positions that follow the commanded targets at once, except where something blocks them."""

    def __init__(self, names):
        self.q = {name: 0.0 for name in names}
        self.ctrl = dict(self.q)
        self.blocked = {}  # joint -> the value it cannot pass (going up)

    def read(self):
        return dict(self.q)

    def write(self, targets):
        self.ctrl.update(targets)
        for name, value in targets.items():
            self.q[name] = min(value, self.blocked.get(name, value))


@needs_body
class ProviderTest(unittest.TestCase):
    def setUp(self):
        import motion_provider
        from robot_body.profile import load_profile
        self.module = motion_provider
        profile = load_profile(PROFILE)
        self.world = FakeWorld(profile.names())
        chains = {arm: FakeChain(joints) for arm, joints in XYZ.items()}
        support = {arm: ('lift_joint',) for arm in XYZ}
        self.provider = motion_provider.MotionProvider(
            profile, chains, support, motion_provider.MotionSettings(), self.world.read, self.world.write,
            stall_s=0.3)
        self.stop = threading.Event()
        self.slow = 0.0005  # wall seconds between ticks
        self.thread = threading.Thread(target=self._physics, daemon=True)
        self.thread.start()
        self.addCleanup(self._end)

    def _physics(self):
        while not self.stop.is_set():
            self.provider.tick(DT)
            time.sleep(self.slow)

    def _end(self):
        self.stop.set()
        self.thread.join(timeout=5)

    def test_joint_state_and_tool_pose_read_the_world(self):
        self.assertEqual(self.provider.joint_state()['lift_joint'], 0.0)
        pose = self.provider.tool_pose('left')
        self.assertEqual((list(pose['position']), list(pose['quaternion'])), ([0, 0, 0], list(IDENTITY)))

    def test_unknown_arm_joint_empty_or_out_of_limit_targets_are_bad_input(self):
        bad = [lambda: self.provider.tool_pose('middle'),
               lambda: self.provider.move_joints({}, 1.0),
               lambda: self.provider.move_joints({'nose_joint': 0.1}, 1.0),
               lambda: self.provider.move_joints({'lift_joint': -0.9}, 1.0),
               lambda: self.provider.move_cartesian('middle', [0, 0, 0], IDENTITY, 1.0)]
        for call in bad:
            self.assertRaises(ValueError, call)
        self.assertEqual(self.world.ctrl['lift_joint'], 0.0)

    def test_a_joint_move_succeeds_when_the_joint_arrives(self):
        out = self.provider.move_joints({'head_joint1': 0.3, 'lift_joint': -0.02}, 1.0)
        self.assertEqual((out['success'], out['status']), (True, 'succeeded'), out)
        self.assertAlmostEqual(out['final']['head_joint1'], 0.3, places=3)
        self.assertAlmostEqual(out['final']['lift_joint'], -0.02, places=3)

    def test_a_blocked_joint_is_a_failure_with_the_real_position_and_keeps_pushing(self):
        self.world.blocked['gripper_l_joint1'] = 0.5
        out = self.provider.move_joints({'gripper_l_joint1': 1.0}, 1.0)
        self.assertEqual((out['success'], out['status']), (False, 'aborted'), out)
        self.assertEqual(out['final'], {'gripper_l_joint1': 0.5})
        self.assertEqual(self.world.ctrl['gripper_l_joint1'], 1.0)  # a gripper must keep squeezing

    def test_a_straight_line_move_puts_the_tool_on_the_target(self):
        out = self.provider.move_cartesian('left', [0.1, 0.2, 0.05], IDENTITY, 1.0)
        self.assertTrue(out['success'], out)
        for got, wanted in zip(self.provider.tool_pose('left')['position'], [0.1, 0.2, 0.05]):
            self.assertAlmostEqual(got, wanted, delta=0.0021)  # reported only once the tool has settled

    def test_an_unreachable_pose_is_success_false_and_nothing_moves(self):
        out = self.provider.move_cartesian('left', [2.0, 0.1, 0.0], IDENTITY, 1.0)
        self.assertEqual((out['success'], out['status']), (False, 'unreachable'), out)
        self.assertEqual(self.world.ctrl['arm_l_joint1'], 0.0)

    def test_a_tool_that_does_not_arrive_is_a_failure(self):
        self.world.blocked['arm_l_joint1'] = 0.05
        out = self.provider.move_cartesian('left', [0.3, 0.1, 0.0], IDENTITY, 1.0)
        self.assertFalse(out['success'], out)
        self.assertEqual(out['status'], 'aborted')

    def _in_background(self, call):
        box = {}
        thread = threading.Thread(target=lambda: box.update(result=call()), daemon=True)
        self.slow = 0.01  # slow ticks: the first move is still running when the second arrives
        thread.start()
        deadline = time.time() + 5
        while self.world.ctrl == {name: 0.0 for name in self.world.ctrl} and time.time() < deadline:
            time.sleep(0.005)
        return thread, box

    def test_a_second_move_of_a_busy_joint_is_refused_and_the_first_still_arrives(self):
        thread, box = self._in_background(lambda: self.provider.move_joints({'arm_l_joint1': 0.3}, 1.0))
        second = self.provider.move_joints({'arm_l_joint1': -0.3}, 1.0)
        other_arm = self.provider.move_joints({'arm_r_joint1': 0.05}, 1.0)
        thread.join(timeout=20)
        self.assertEqual((second['success'], second['status']), (False, 'busy'), second)
        self.assertTrue(other_arm['success'], other_arm)
        self.assertTrue(box['result']['success'], box)
        self.assertAlmostEqual(self.world.q['arm_l_joint1'], 0.3, places=3)

    def test_the_lift_cannot_move_under_a_running_straight_line_move(self):
        thread, box = self._in_background(
            lambda: self.provider.move_cartesian('left', [0.2, 0.1, 0.0], IDENTITY, 1.0))
        lift = self.provider.move_joints({'lift_joint': -0.1}, 1.0)
        thread.join(timeout=20)
        self.assertEqual(lift['status'], 'busy', lift)
        self.assertTrue(box['result']['success'], box)
        self.assertTrue(self.provider.move_joints({'lift_joint': -0.01}, 1.0)['success'])  # free again

    def test_physics_that_stops_stepping_ends_the_move_instead_of_hanging(self):
        self._end()
        out = self.provider.move_joints({'head_joint1': 0.3}, 1.0)
        self.assertFalse(out['success'], out)
        self.assertIn('not stepping', out['message'])


if __name__ == '__main__':
    unittest.main()
