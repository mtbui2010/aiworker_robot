"""The ROS 2 camera publisher of the scene server: topic data, the publish loop, the OFF-safe start.

No rclpy, no mujoco, no docker: the publisher is driven with a fake frame source and a fake publish function; the ROS
message building is checked against fake rclpy / sensor_msgs modules.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import sys
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'sim' / 'scripts'))  # scene_server.py imports its sibling modules the same way
sys.path.insert(0, str(ROOT))

from aiworker_robot import camera_topics  # noqa: E402
import camera_publisher  # noqa: E402

CAMERAS = ('head_cam', 'wrist_l_cam', 'wrist_r_cam', 'overview')


class TopicDataTest(unittest.TestCase):
    def test_topics_follow_the_namespace_and_pattern_of_the_data_file(self):
        topics = {name: camera_topics.topic_for(name) for name in CAMERAS}
        self.assertEqual(topics['head_cam'], '/aiworker/head_cam/image_raw')
        self.assertEqual(topics['overview'], '/aiworker/overview/image_raw')
        self.assertEqual(len(set(topics.values())), 4)

    def test_every_value_in_the_data_file_has_a_source_and_a_ref(self):
        data = yaml.safe_load(camera_topics.DATA_FILE.read_text())
        for key, fact in data['camera_topics'].items():
            self.assertIn(fact['source'], ('sourced', 'assumed'), key)
            self.assertTrue(fact['ref'], key)

    def test_the_rate_can_be_set_by_a_variable_and_a_bad_value_is_refused(self):
        self.assertEqual(camera_topics.rate_hz({}), 10.0)  # the data file default
        self.assertEqual(camera_topics.rate_hz({'AIWORKER_CAMERA_HZ': '4'}), 4.0)
        with self.assertRaises(ValueError):
            camera_topics.rate_hz({'AIWORKER_CAMERA_HZ': '0'})

    def test_the_ros_domain_of_the_sim_is_not_one_of_kcare(self):
        for line in (ROOT / 'sim' / 'docker' / 'ros' / 'humble.env').read_text().splitlines():
            if line.startswith('RUN_DOMAIN_ID='):
                self.assertNotIn(int(line.split('=')[1]), (31, 32, 41, 43))


class Frame(bytes):
    """What backend.camera_frame returns (robot_body RgbFrame): the pixel bytes with .width and .height."""

    def __new__(cls, width=4, height=2):
        frame = super().__new__(cls, bytes(range(width * height * 3)))
        frame.width, frame.height = width, height
        return frame


class PublishLoopTest(unittest.TestCase):
    def setUp(self):
        self.lock = threading.Lock()
        self.published = []
        self.lock_held_while_rendering = []

    def frame_source(self, name):
        self.lock_held_while_rendering.append(self.lock.locked())
        return Frame()

    def publish(self, topic, frame, sim_time):
        self.published.append((topic, frame.width, frame.height, sim_time))

    def make(self, frame_source=None, rate_hz=50.0):
        return camera_publisher.CameraPublisher(
            frame_source or self.frame_source, self.lock, CAMERAS, self.publish,
            rate_hz=rate_hz, sim_time=lambda: 12.5)

    def test_one_round_publishes_every_camera_on_its_topic(self):
        self.make().publish_once()
        self.assertEqual([p[0] for p in self.published],
                         ['/aiworker/%s/image_raw' % name for name in CAMERAS])
        self.assertEqual(self.published[0][1:], (4, 2, 12.5))

    def test_frames_are_rendered_under_the_physics_lock_and_published_outside_it(self):
        held_in_publish = []
        publisher = self.make()
        publisher.publish = lambda topic, frame, t: held_in_publish.append(self.lock.locked())
        publisher.publish_once()
        self.assertTrue(all(self.lock_held_while_rendering))
        self.assertFalse(any(held_in_publish))  # DDS publishing must not stall the physics

    def test_a_camera_that_fails_is_skipped_and_the_others_still_publish(self):
        def source(name):
            if name == 'head_cam':
                raise RuntimeError('no GL')
            return Frame()
        logs = []
        publisher = self.make(source)
        publisher.log = logs.append
        publisher.publish_once()
        publisher.publish_once()
        self.assertEqual(len(self.published), 6)  # 3 cameras x 2 rounds
        self.assertEqual(len([l for l in logs if 'head_cam' in l]), 1)  # the failure is logged once, not per frame

    def test_the_thread_runs_at_about_the_rate_and_stops(self):
        publisher = self.make(rate_hz=20.0)
        publisher.start()
        time.sleep(0.6)
        publisher.stop()
        rounds = len(self.published) / len(CAMERAS)
        self.assertTrue(4 <= rounds <= 14, rounds)  # 20 Hz for 0.6 s is about 12
        count = len(self.published)
        time.sleep(0.2)
        self.assertEqual(len(self.published), count)  # no frame after stop()


class FakeRos:
    """Fake rclpy + sensor_msgs: enough for the publisher to build and send an Image."""

    def __init__(self):
        self.sent = []
        ros = self

        class Publisher:
            def __init__(self, topic):
                self.topic = topic

            def publish(self, msg):
                ros.sent.append((self.topic, msg))

        class Node:
            def create_publisher(self, msg_type, topic, qos):
                ros.qos = qos
                return Publisher(topic)

        class Image:
            def __init__(self):
                self.header = types.SimpleNamespace(stamp=types.SimpleNamespace(sec=0, nanosec=0), frame_id='')

        self.rclpy = types.ModuleType('rclpy')
        self.rclpy.ok = lambda: True
        self.rclpy.init = lambda: None
        self.rclpy.create_node = lambda name: Node()
        sensor = types.ModuleType('sensor_msgs')
        sensor.msg = types.ModuleType('sensor_msgs.msg')
        sensor.msg.Image = Image
        self.modules = {'rclpy': self.rclpy, 'sensor_msgs': sensor, 'sensor_msgs.msg': sensor.msg}


class RosImagePublisherTest(unittest.TestCase):
    def test_the_image_message_is_rgb8_with_the_frame_bytes_and_the_sim_time(self):
        fake = FakeRos()
        with mock.patch.dict(sys.modules, fake.modules):
            ros = camera_publisher.RosImagePublisher(CAMERAS)
            ros.publish('/aiworker/head_cam/image_raw', Frame(4, 2), 12.5)
        topic, msg = fake.sent[0]
        self.assertEqual(topic, '/aiworker/head_cam/image_raw')
        self.assertEqual((msg.width, msg.height, msg.encoding, msg.step), (4, 2, 'rgb8', 12))
        self.assertEqual(bytes(msg.data), bytes(Frame(4, 2)))
        self.assertEqual((msg.header.stamp.sec, msg.header.stamp.nanosec), (12, 500000000))
        self.assertEqual(msg.header.frame_id, 'head_cam_optical_frame')


class OffSafeStartTest(unittest.TestCase):
    def test_without_rclpy_nothing_starts_and_one_line_says_so(self):
        logs = []
        with mock.patch.dict(sys.modules, {'rclpy': None}):  # None makes `import rclpy` raise ImportError
            result = camera_publisher.start_ros_cameras(lambda n: Frame(), threading.Lock(), CAMERAS, logs.append)
        self.assertIsNone(result)
        self.assertEqual(len(logs), 1)
        self.assertIn('rclpy', logs[0])
        self.assertIn('HTTP only', logs[0])

    def test_the_off_switch_wins_even_with_rclpy(self):
        logs = []
        fake = FakeRos()
        with mock.patch.dict(sys.modules, fake.modules):
            result = camera_publisher.start_ros_cameras(
                lambda n: Frame(), threading.Lock(), CAMERAS, logs.append, env={'AIWORKER_ROS_CAMERAS': 'off'})
        self.assertIsNone(result)
        self.assertIn('HTTP only', logs[0])

    def test_with_rclpy_a_running_publisher_is_returned_and_its_topics_are_logged(self):
        logs = []
        fake = FakeRos()
        with mock.patch.dict(sys.modules, fake.modules):
            publisher = camera_publisher.start_ros_cameras(
                lambda n: Frame(), threading.Lock(), CAMERAS, logs.append, env={'AIWORKER_CAMERA_HZ': '50'})
            time.sleep(0.2)
            publisher.stop()
        self.assertIn('/aiworker/overview/image_raw', logs[0])
        self.assertGreaterEqual(len(fake.sent), 4)


if __name__ == '__main__':
    unittest.main()


class CachedRendererTest(unittest.TestCase):
    """scene_loader.CachedRenderer: one renderer for many frames (creating one is the ~200 ms cost), run against a fake mujoco."""

    def setUp(self):
        created = self.created = []

        class Renderer:
            def __init__(self, model, height, width):
                self.size, self.camera = (width, height), None
                created.append(self)
                self.closed = False

            def update_scene(self, data, camera):
                self.camera = camera

            def render(self):
                return (self.size, self.camera)

            def close(self):
                self.closed = True

        fake = types.ModuleType('mujoco')
        fake.Renderer = Renderer
        with mock.patch.dict(sys.modules, {'mujoco': fake}):
            import importlib.util
            spec = importlib.util.spec_from_file_location('scene_loader_fake_mujoco', ROOT / 'sim' / 'scripts' / 'scene_loader.py')
            self.loader = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(self.loader)

    def test_many_frames_of_all_cameras_create_one_renderer(self):
        cached = self.loader.CachedRenderer(model=None)
        frames = [cached.render(None, name, 640, 480) for name in CAMERAS * 3]
        self.assertEqual(len(self.created), 1)
        self.assertEqual(frames[3], ((640, 480), 'overview'))  # the camera of each call is the one rendered

    def test_a_second_size_gets_its_own_renderer_and_close_frees_all(self):
        cached = self.loader.CachedRenderer(model=None)
        cached.render(None, 'head_cam', 640, 480)
        cached.render(None, 'head_cam', 320, 240)
        self.assertEqual(len(self.created), 2)
        cached.close()
        self.assertTrue(all(r.closed for r in self.created))
