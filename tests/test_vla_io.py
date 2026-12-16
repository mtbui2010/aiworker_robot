"""The robot side of `vla_bin` (_vla_io): conversions and the command split, with a fake motion client and a fake camera feed."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import unittest

from unittest import mock

import numpy as np

from aiworker_robot.skills import _vla_io as io_
from aiworker_robot.skills._motion_client import JointState
from aiworker_robot.skills.vla_bin import NAMES

try:
    import cv2  # noqa: F401
    HAS_CV2 = True
except ImportError:
    HAS_CV2 = False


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


class CameraWait(unittest.TestCase):
    """The first frame of a camera needs the discovery: each camera gets its own wait, not only the first one asked."""

    def feed(self):
        import threading
        feed = object.__new__(io_.CameraFeed)  # no rclpy: only the frame table
        feed._latest, feed._warm, feed._lock = {}, set(), threading.Lock()
        return feed

    def test_a_camera_that_is_late_is_waited_for_even_after_another_one_answered(self):
        import threading
        import time
        feed = self.feed()
        feed._latest['head'] = (time.monotonic(), b'x')

        def late():
            time.sleep(0.3)
            feed._latest['wrist_r'] = (time.monotonic(), b'y')
        threading.Thread(target=late).start()
        with mock.patch.object(io_, 'STARTUP_WAIT_S', 3.0):
            self.assertEqual(feed.newest('head'), b'x')
            self.assertEqual(feed.newest('wrist_r'), b'y')

    def test_a_camera_that_never_answers_is_an_error_after_the_wait(self):
        feed = self.feed()
        with mock.patch.object(io_, 'STARTUP_WAIT_S', 0.3), self.assertRaises(LookupError):
            feed.newest('head')


class FakeClient:
    """A motion client that only reads: the commands do not go through it any more."""

    def __init__(self, safety=None):
        self.safety = safety or {'armed': True, 'estopped': False, 'stale': False, 'link': 'ok'}
        self.fetches = 0

    def joint_state(self):
        return JointState({name: 0.1 * i for i, name in enumerate(NAMES)})

    def fetch(self, path, body=None, keys=()):
        assert path == '/safety'
        self.fetches += 1
        return dict(self.safety)


class FakePublisher:
    def __init__(self):
        self.sent = []

    def publish(self, side, joints, positions):
        self.sent.append((side, list(joints), [round(float(v), 4) for v in positions]))


class FakeFeed:
    def newest(self, name):
        raise LookupError('no recent frame from camera %s' % name)


class Robot(unittest.TestCase):
    def make(self, **safety):
        client = FakeClient(dict({'armed': True, 'estopped': False, 'stale': False, 'link': 'ok'}, **safety))
        publisher = FakePublisher()
        robot = io_.RosIO({}, NAMES, client=client, feed=FakeFeed(), publisher=publisher)
        robot.safety_every_s = 0.0  # look at the service on every send
        return robot, client, publisher

    def test_the_state_is_in_the_order_of_the_training_data(self):
        robot, _, _ = self.make()
        state = robot.read_state()
        self.assertEqual(state.shape, (16,))
        self.assertAlmostEqual(float(state[8]), 0.8, places=5)

    def test_send_publishes_one_point_per_side_with_the_arm_joints_and_the_gripper(self):
        robot, _, publisher = self.make()
        action = np.arange(16, dtype=np.float32) * 0.01
        robot.send(action)
        self.assertEqual([sent[0] for sent in publisher.sent], ['left', 'right'])
        side, joints, positions = publisher.sent[0]
        self.assertEqual(joints, ['arm_l_joint%d' % i for i in range(1, 8)] + ['gripper_l_joint1'])
        self.assertEqual(positions, [round(float(v), 4) for v in action[:8]])
        self.assertEqual(publisher.sent[1][1][-1], 'gripper_r_joint1')

    def test_a_value_outside_the_joint_limits_is_cut_to_the_limit(self):
        robot, _, publisher = self.make()
        action = np.zeros(16, np.float32)
        action[3] = 2.0   # arm_l_joint4 limit is 1.0786
        action[7] = 5.0   # gripper limit is 1.1
        robot.send(action)
        positions = publisher.sent[0][2]
        self.assertAlmostEqual(positions[3], 1.0786, places=4)
        self.assertAlmostEqual(positions[7], 1.1, places=4)

    def test_a_value_that_is_not_a_number_sends_nothing(self):
        robot, _, publisher = self.make()
        action = np.zeros(16, np.float32)
        action[2] = np.nan
        with self.assertRaises(RuntimeError):
            robot.send(action)
        self.assertEqual(publisher.sent, [])

    def test_nothing_is_sent_when_the_service_is_not_armed_or_stopped_or_stale_or_the_link_is_down(self):
        for bad in ({'armed': False}, {'estopped': True}, {'stale': True}, {'link': 'down'}):
            robot, _, publisher = self.make(**bad)
            with self.assertRaises(RuntimeError, msg=str(bad)):
                robot.send(np.zeros(16, np.float32))
            self.assertEqual(publisher.sent, [], bad)

    def test_the_service_is_asked_at_most_every_safety_period(self):
        robot, client, _ = self.make()
        robot.safety_every_s = 3600.0
        for _ in range(5):
            robot.send(np.zeros(16, np.float32))
        self.assertEqual(client.fetches, 1)

    def test_hold_publishes_the_measured_position_again_and_again(self):
        robot, _, publisher = self.make()
        robot.hold(times=3, pause_s=0.0)
        self.assertEqual(len(publisher.sent), 6)  # three times, both sides
        self.assertEqual(publisher.sent[0][2][0], 0.0)
        self.assertAlmostEqual(publisher.sent[0][2][1], 0.1, places=4)

    def test_a_silent_camera_is_an_error_not_an_old_picture(self):
        robot, _, _ = self.make()
        with self.assertRaises(LookupError):
            robot.read()


if __name__ == '__main__':
    unittest.main()
