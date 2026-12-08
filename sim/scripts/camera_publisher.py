"""Publish the scene cameras as ROS 2 sensor_msgs/Image topics (live streams for robot_agent's ros_topic cameras).

Used by scene_server.py. Frames come from the same backend.camera_frame the HTTP routes use, rendered under the same lock
as the physics step. Topic names, encoding and rate are data (aiworker_robot/configs/site_connections.yaml, section camera_topics).
OFF-safe: rclpy is imported only in start_ros_cameras(); without it the scene server runs as before (HTTP only).
"""
import array
import os
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # the repo root, for the aiworker_robot package

from aiworker_robot import camera_topics  # noqa: E402

OFF_VARIABLE = 'AIWORKER_ROS_CAMERAS'  # =off keeps the scene server HTTP only even when rclpy is there
NODE_NAME = 'aiworker_cameras'
QOS_DEPTH = 10  # reliable, keep last 10: what robot_agent's topic agents subscribe with


class CameraPublisher:
    """A thread that renders every camera at `rate_hz` and hands each frame to `publish(topic, frame, sim_time)`."""

    def __init__(self, frame_source, lock, cameras, publish, rate_hz=10.0, sim_time=lambda: 0.0, log=print):
        self.frame_source = frame_source  # camera name -> frame: H*W*3 bytes with .width, .height
        self.lock = lock  # the lock the physics thread holds while it steps
        self.cameras = tuple(cameras)
        self.publish = publish
        self.rate_hz = rate_hz
        self.sim_time = sim_time
        self.log = log
        self._failed = set()  # cameras whose failure was already logged
        self._stop = threading.Event()
        self._thread = None

    def publish_once(self):
        """Render each camera under the lock, then publish it outside the lock (DDS must not stall the physics)."""
        for name in self.cameras:
            try:
                with self.lock:
                    frame = self.frame_source(name)
                    stamp = self.sim_time()
                self.publish(camera_topics.topic_for(name), frame, stamp)
            except Exception as err:  # one bad camera must not stop the others
                if name not in self._failed:
                    self._failed.add(name)
                    self.log('ROS camera %s: %s: %s (skipped; further errors of this camera are not logged)'
                             % (name, type(err).__name__, err))

    def _loop(self):
        period = 1.0 / self.rate_hz
        next_time = time.monotonic()
        while not self._stop.is_set():
            self.publish_once()
            next_time += period
            delay = next_time - time.monotonic()
            if delay < 0:  # rendering is slower than the rate: do not try to catch up
                next_time = time.monotonic()
                delay = 0
            self._stop.wait(delay)

    def start(self):
        self._thread = threading.Thread(target=self._loop, name='ros-cameras', daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)


class RosImagePublisher:
    """One rclpy publisher per camera topic; publish() builds an rgb8 sensor_msgs/Image."""

    def __init__(self, cameras):
        import rclpy  # noqa: PLC0415  (lazy: the scene server must start without ROS)
        from sensor_msgs.msg import Image  # noqa: PLC0415
        if not rclpy.ok():
            rclpy.init()
        self._image = Image
        self._encoding = camera_topics.encoding()
        self._node = rclpy.create_node(NODE_NAME)
        self._frame_ids = {camera_topics.topic_for(c): camera_topics.frame_id_for(c) for c in cameras}
        self._publishers = {topic: self._node.create_publisher(Image, topic, QOS_DEPTH) for topic in self._frame_ids}

    def publish(self, topic, frame, sim_time):
        msg = self._image()
        msg.header.stamp.sec = int(sim_time)  # the simulation clock, like the scene's /health sim_time
        msg.header.stamp.nanosec = int((sim_time % 1) * 1e9)
        msg.header.frame_id = self._frame_ids[topic]
        msg.width, msg.height = frame.width, frame.height
        msg.encoding = self._encoding
        msg.step = frame.width * 3  # rgb8: 3 bytes per pixel
        # the frame is the pixel bytes (RgbFrame); assigning plain bytes would convert element by element (very slow)
        msg.data = array.array('B', frame)
        self._publishers[topic].publish(msg)


def start_ros_cameras(frame_source, lock, cameras, log=print, env=None, sim_time=lambda: 0.0):
    """Start the publisher and return it, or return None (and log one line) when ROS is off or not importable."""
    env = os.environ if env is None else env
    if env.get(OFF_VARIABLE, '').strip().lower() in ('0', 'off', 'false', 'no'):
        log('ROS camera topics: off (%s=%s), HTTP only' % (OFF_VARIABLE, env[OFF_VARIABLE]))
        return None
    try:
        ros = RosImagePublisher(cameras)
    except ImportError as err:  # rclpy or sensor_msgs not importable: the sim stays HTTP only
        log('ROS camera topics: off (rclpy not importable: %s), HTTP only' % err)
        return None
    rate = camera_topics.rate_hz(env)
    publisher = CameraPublisher(frame_source, lock, cameras, ros.publish, rate, sim_time, log)
    publisher.start()
    topics = ', '.join(camera_topics.topic_for(c) for c in cameras)
    log('ROS camera topics: %d cameras at %g Hz (domain %s): %s' % (len(cameras), rate, env.get('ROS_DOMAIN_ID', 'default'), topics))
    return publisher
