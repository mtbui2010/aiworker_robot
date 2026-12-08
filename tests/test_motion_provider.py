"""sim/scripts/motion_provider.py: the old motion routes (/joint_states, /tool_pose, /move_joints, /move_cartesian)
as a thin adapter over the unified API.

robot_body's FakeDriver stands for the robot, so only robot_body is needed: no mujoco. The fake tool pose is the
declared tool position shifted by the first three joints of the arm. The rules themselves (limits, timeout,
cancel, estop) are the core's and are tested by the shared behaviour suite (tests/behaviour).
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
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

FINGER = 'gripper_l_joint1'


def commanded_fake(declaration, **options):
    """A FakeDriver that also tells its targets, as the AI Worker's drivers do."""
    from robot_body.unified.fake import FakeDriver

    class Commanded(FakeDriver):
        def __init__(self):
            self.sent = {}  # what was last commanded, by joint
            super().__init__(declaration, **options)

        def start(self, goal):
            fingers = {'left': FINGER, 'right': 'gripper_r_joint1'}
            if hasattr(goal, 'width'):
                self.sent[fingers[goal.name]] = (1.0 - goal.width / 0.1076) * 1.1
            else:
                self.sent.update(getattr(goal, 'targets', {}))
            return super().start(goal)

        def commands(self):
            return {**{name: 0.0 for name in self.state().joints}, FINGER: 0.0, 'gripper_r_joint1': 0.0, **self.sent}

    return Commanded()


def provider(test, **options):
    """(MotionProvider, driver) over a fresh fake robot; closed after the test."""
    import motion_provider
    from robot_body.unified.declaration import load_declaration

    from aiworker_robot.service import AiworkerAPI
    declaration = load_declaration(ROOT / 'robot.yaml', 'ffw_bg2', backend='fake')  # D1: the BG2 is named, the default is the SG2 now
    driver = commanded_fake(declaration, **options)
    driver.holding_joints = lambda arm: ('lift_joint',)  # as the MuJoCo driver says
    api = AiworkerAPI(declaration, driver, log=lambda record: None)
    test.addCleanup(api.close)
    return motion_provider.MotionProvider(api), driver


@needs_body
class ProviderTest(unittest.TestCase):
    def setUp(self):
        self.provider, self.driver = provider(self)

    def test_joint_state_lists_all_19_joints_with_the_grippers_as_finger_angles(self):
        state = self.provider.joint_state()
        self.assertEqual(len(state), 19)
        self.assertEqual((state['lift_joint'], state[FINGER]), (0.0, 0.0))  # the fake starts open

    def test_tool_pose_reads_the_robot(self):
        pose = self.provider.tool_pose('left')
        self.assertEqual(pose, {'position': [0.0, 0.0, -0.2], 'quaternion': [1.0, 0.0, 0.0, 0.0]})

    def test_unknown_arm_joint_empty_or_out_of_limit_targets_are_bad_input_and_nothing_moves(self):
        bad = [lambda: self.provider.tool_pose('middle'),
               lambda: self.provider.move_joints({}, 1.0),
               lambda: self.provider.move_joints({'nose_joint': 0.1}, 1.0),
               lambda: self.provider.move_joints({'lift_joint': -0.9}, 1.0),
               lambda: self.provider.move_joints({'head_joint1': 0.2, FINGER: 1.4}, 1.0),
               lambda: self.provider.move_cartesian('middle', [0, 0, 0], [1, 0, 0, 0], 1.0)]
        for call in bad:
            self.assertRaises(ValueError, call)
        self.assertEqual(self.driver.sent, {})

    def test_a_joint_move_succeeds_when_the_joint_arrives(self):
        out = self.provider.move_joints({'head_joint1': 0.3, 'lift_joint': -0.02}, 1.0)
        self.assertEqual((out['success'], out['status'], out['code']), (True, 'succeeded', ''), out)
        self.assertAlmostEqual(out['final']['head_joint1'], 0.3, delta=0.011)
        self.assertAlmostEqual(out['final']['lift_joint'], -0.02, delta=0.004)

    def test_a_finger_angle_target_moves_the_gripper(self):
        out = self.provider.move_joints({FINGER: 0.55, 'head_joint1': 0.1}, 1.0)
        self.assertTrue(out['success'], out)
        self.assertAlmostEqual(out['final'][FINGER], 0.55, delta=0.02)
        self.assertAlmostEqual(out['final']['head_joint1'], 0.1, delta=0.011)

    def test_a_blocked_joint_is_a_failure_with_the_real_position(self):
        from robot_body.unified.fake import Fault
        self.driver.inject(Fault.BLOCKED, 'head_joint1', 0.1)
        out = self.provider.move_joints({'head_joint1': 0.3}, 1.0)
        self.assertEqual((out['success'], out['status'], out['code']), (False, 'aborted', 'blocked'), out)
        self.assertAlmostEqual(out['final']['head_joint1'], 0.1, places=3)

    def test_a_close_that_stops_on_something_succeeds_as_blocked_and_keeps_its_command(self):
        from robot_body.unified.fake import Fault
        self.driver.inject(Fault.BLOCKED, 'left', 0.05)
        out = self.provider.move_joints({FINGER: 1.1}, 1.0)
        self.assertEqual((out['success'], out['blocked']), (True, True), out)
        self.assertEqual(self.provider.joint_commands()[FINGER], 1.1)  # told to close, stopped short
        self.assertLess(self.provider.joint_state()[FINGER], 0.6)

    def test_a_stalled_move_times_out_and_the_robot_is_stopped(self):
        from robot_body.unified.fake import Fault
        self.driver.inject(Fault.STALLED, 'head_joint1')
        out = self.provider.move_joints({'head_joint1': 0.6}, 1.0)
        self.assertEqual((out['success'], out['status'], out['code']), (False, 'timeout', 'timeout'), out)
        self.assertGreater(self.driver.stop_count, 0)

    def test_a_straight_line_move_puts_the_tool_on_the_target(self):
        wanted = [0.1, 0.2, -0.15]
        out = self.provider.move_cartesian('left', wanted, [1, 0, 0, 0], 1.0)
        self.assertTrue(out['success'], out)
        for got, want in zip(self.provider.tool_pose('left')['position'], wanted):
            self.assertAlmostEqual(got, want, delta=0.011)

    def test_a_blocked_straight_line_is_a_failure(self):
        from robot_body.unified.fake import Fault
        self.driver.inject(Fault.BLOCKED, 'arm_l_joint1', 0.05)
        out = self.provider.move_cartesian('left', [0.3, 0.1, -0.2], [1, 0, 0, 0], 1.0)
        self.assertEqual((out['success'], out['code']), (False, 'blocked'), out)

    def test_an_unreachable_pose_is_success_false_and_nothing_moves(self):
        out = self.provider.move_cartesian('left', [0.0, 0.0, -0.2], [0, 0, 0, 1], 1.0)  # the fake cannot turn
        self.assertEqual((out['success'], out['status'], out['code']), (False, 'unreachable', 'unreachable'), out)
        self.assertEqual(self.driver.sent, {})

    def test_the_emergency_stop_is_said_in_the_reply(self):
        self.provider.api.estop()
        out = self.provider.move_joints({'head_joint1': 0.1}, 1.0)
        self.assertEqual((out['success'], out['status'], out['code']), (False, 'estopped', 'estop'), out)


@needs_body
class ConcurrentMoves(unittest.TestCase):
    def setUp(self):
        self.provider, self.driver = provider(self, realtime=True)

    def _in_background(self, call):
        box = {}
        thread = threading.Thread(target=lambda: box.update(result=call()), daemon=True)
        thread.start()
        deadline = time.time() + 5
        while not self.provider.api.busy_parts() and time.time() < deadline:
            time.sleep(0.005)
        return thread, box

    def test_a_second_move_of_a_busy_joint_is_refused_and_the_first_still_arrives(self):
        thread, box = self._in_background(lambda: self.provider.move_joints({'arm_l_joint1': 0.3}, 1.0))
        second = self.provider.move_joints({'arm_l_joint1': -0.3}, 1.0)
        other_arm = self.provider.move_joints({'arm_r_joint1': 0.05}, 1.0)
        thread.join(timeout=30)
        self.assertEqual((second['success'], second['status'], second['code']), (False, 'busy', 'busy'), second)
        self.assertIn('arm_l_joint1', second['final'])
        self.assertTrue(other_arm['success'], other_arm)
        self.assertTrue(box['result']['success'], box)

    def test_the_lift_cannot_move_under_a_running_straight_line_move(self):
        thread, box = self._in_background(
            lambda: self.provider.move_cartesian('left', [0.3, 0.2, -0.2], [1, 0, 0, 0], 1.0))
        lift = self.provider.move_joints({'lift_joint': -0.1}, 1.0)
        thread.join(timeout=30)
        self.assertEqual(lift['status'], 'busy', lift)
        self.assertTrue(box['result']['success'], box)
        self.assertTrue(self.provider.move_joints({'lift_joint': -0.01}, 1.0)['success'])  # free again


if __name__ == '__main__':
    unittest.main()
