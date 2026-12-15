"""The robot side of `vla_bin` (_vla_io): conversions and the command split, with a fake motion client and a fake camera feed."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import unittest

import numpy as np

from aiworker_robot.skills import _vla_io as io_
from aiworker_robot.skills._motion_client import JointState, finger_angle
from aiworker_robot.skills.vla_bin import NAMES

try:
    import cv2  # noqa: F401
    HAS_CV2 = True
except ImportError:
    HAS_CV2 = False


class Widths(unittest.TestCase):
    def test_the_width_of_a_finger_joint_value_is_the_inverse_of_finger_angle(self):
        for width in (0.0, 0.03, 0.0715, 0.1):
            self.assertAlmostEqual(io_.width_from_angle(finger_angle(width)), width, places=6)


class Split(unittest.TestCase):
    def test_a_16_d_action_splits_into_14_arm_targets_and_two_gripper_values(self):
        action = np.arange(16, dtype=np.float32) / 10
        arms, grippers = io_.split_action(action, NAMES)
        self.assertEqual(len(arms), 14)
        self.assertNotIn('gripper_l_joint1', arms)
        self.assertAlmostEqual(arms['arm_l_joint1'], 0.0)
        self.assertAlmostEqual(arms['arm_r_joint1'], 0.8)  # index 8 of the data order
        self.assertAlmostEqual(grippers['left'], 0.7)  # index 7
        self.assertAlmostEqual(grippers['right'], 1.5)  # index 15


class Gate(unittest.TestCase):
    def test_a_gripper_is_sent_first_then_only_on_a_real_change(self):
        gate = io_.GripperGate()
        self.assertTrue(gate.wanted('left', 0.10))
        self.assertFalse(gate.wanted('left', 0.102))  # 2 mm: not worth a command
        self.assertTrue(gate.wanted('left', 0.05))
        self.assertTrue(gate.wanted('right', 0.10))  # its own memory


@unittest.skipUnless(HAS_CV2, 'cv2 not installed here')
class Frames(unittest.TestCase):
    def test_a_wrist_frame_is_turned_then_resized_exactly_like_the_export(self):
        # the export: the stored 424x240 jpeg -> rotate 90 (numpy) -> cv2.resize INTER_AREA to 480 wide x 640 high
        import cv2
        rng = np.random.default_rng(0)
        img = rng.integers(0, 255, (240, 424, 3), dtype=np.uint8)
        out = io_.prepare_wrist(img)
        self.assertEqual(out.shape, (640, 480, 3))
        want = cv2.resize(np.ascontiguousarray(np.rot90(img, 1)), (480, 640), interpolation=cv2.INTER_AREA)
        self.assertTrue(np.array_equal(out, want))

    def test_a_wrist_frame_of_another_live_size_first_goes_to_the_recorded_size(self):
        import cv2
        rng = np.random.default_rng(1)
        img = rng.integers(0, 255, (480, 640, 3), dtype=np.uint8)
        recorded = cv2.resize(img, (424, 240), interpolation=cv2.INTER_AREA)
        self.assertTrue(np.array_equal(io_.prepare_wrist(img), io_.prepare_wrist(recorded)))

    def test_a_head_frame_goes_through_the_recorded_672_by_376_to_848_by_480(self):
        import cv2
        rng = np.random.default_rng(2)
        img = rng.integers(0, 255, (720, 1280, 3), dtype=np.uint8)
        recorded = cv2.resize(img, (672, 376), interpolation=cv2.INTER_AREA)
        want = cv2.resize(recorded, (848, 480), interpolation=cv2.INTER_AREA)
        self.assertTrue(np.array_equal(io_.prepare_head(img), want))

    def test_a_head_frame_is_resized_to_848_by_480(self):
        out = io_.prepare_head(np.zeros((720, 1280, 3), np.uint8))
        self.assertEqual(out.shape, (480, 848, 3))

    def test_a_head_frame_of_the_right_size_is_not_touched(self):
        img = np.zeros((480, 848, 3), np.uint8)
        self.assertIs(io_.prepare_head(img), img)

    def test_ros_delivers_bgr_and_the_policy_gets_rgb(self):
        import cv2
        bgr = np.zeros((8, 8, 3), np.uint8)
        bgr[:, :, 0] = 255  # blue in BGR
        ok, jpeg = cv2.imencode('.png', bgr)
        rgb = io_.decode_compressed(jpeg.tobytes())
        self.assertEqual(tuple(rgb[0, 0]), (0, 0, 255))  # blue stays blue in RGB order


class FakeClient:
    def __init__(self, ok=True):
        self.moves, self.grips, self.ok = [], [], ok

    def joint_state(self):
        return JointState({name: 0.1 * i for i, name in enumerate(NAMES)})

    def _reply(self):
        return {'success': self.ok, 'status': 'ok' if self.ok else 'refused', 'message': '' if self.ok else 'not armed'}

    def move_joints(self, targets, scale):
        self.moves.append(dict(targets))
        return self._reply()

    def move_gripper(self, name, width, scale):
        self.grips.append((name, round(width, 4)))
        return self._reply()


class FakeFeed:
    def newest(self, name):
        raise LookupError('no recent frame from camera %s' % name)


class Robot(unittest.TestCase):
    def make(self, ok=True):
        client = FakeClient(ok)
        return io_.RosIO({}, NAMES, client=client, feed=FakeFeed()), client

    def test_the_state_is_in_the_order_of_the_training_data(self):
        robot, _ = self.make()
        state = robot.read_state()
        self.assertEqual(state.shape, (16,))
        self.assertAlmostEqual(float(state[8]), 0.8, places=5)

    def test_send_moves_both_arms_in_one_command_and_each_gripper_once(self):
        robot, client = self.make()
        action = np.zeros(16, np.float32)
        robot.send(action)
        robot.send(action)
        self.assertEqual(len(client.moves), 2)
        self.assertEqual(len(client.moves[0]), 14)
        self.assertEqual(len(client.grips), 2)  # left and right, the second tick changed nothing

    def test_a_refused_move_stops_the_run_with_the_reason(self):
        robot, _ = self.make(ok=False)
        with self.assertRaises(RuntimeError) as caught:
            robot.send(np.zeros(16, np.float32))
        self.assertIn('not armed', str(caught.exception))

    def test_a_silent_camera_is_an_error_not_an_old_picture(self):
        robot, _ = self.make()
        with self.assertRaises(LookupError):
            robot.read()


if __name__ == '__main__':
    unittest.main()
