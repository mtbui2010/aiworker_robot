"""Job C2: the SimBackend of the SG2 sim (aiworker_robot/real/sim_ros_backend.py), the part robot_body's ROS bridge calls.

The bridge (robot_body.simros) publishes the profile's topics from a backend and gives it joint trajectories. Here the backend
is checked against a FakeTransport (no ROS): on a FakeLink and a stub world everywhere, and on the real MujocoLink (the SG2 in
MuJoCo, sim python only: a trajectory moves the sim, the cameras and depth have the right shape and dtype). Rule R14's proof,
`r14_problems(profile, backend) == []`, is the last test. Needs robot_body with `simros` (branch ros-sim); without it: skip.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import math
import os
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault('MUJOCO_GL', 'egl')  # headless rendering; set before mujoco is imported
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'sim' / 'scripts'))  # scene_loader

from aiworker_robot import profile as facts
from aiworker_robot.real.link import FakeLink
from aiworker_robot.real.profile import load_real_profile

try:
    import numpy
    from robot_body.simros import FakeTransport, Odom, Scan, SimRosBridge, r14_problems
    from robot_body.unified.mujoco.rgbd import RgbdShot
    from aiworker_robot.real.sim_ros_backend import MujocoSimBackend
    HAVE_SIMROS = True
except ImportError:  # no numpy, or a robot_body without the simros package, or the backend is not written yet
    HAVE_SIMROS = False

try:
    import mujoco  # noqa: F401
    import scene_loader
    HAVE_SIM = scene_loader.models_available()
except ImportError:  # the system python has no mujoco
    HAVE_SIM = False

ARM = 'arm_l_controller'
ARM_TOPIC = '/arm_l_controller/joint_trajectory'
JOINT = 'arm_l_joint1'
WIDTH, HEIGHT = 8, 6  # the stub world's pictures are tiny: only shapes and values matter


class StubWorld:
    """What MujocoWorld offers the backend: rgbd(camera) -> RgbdShot, camera_names()."""

    def __init__(self):
        self.shots = 0

    def camera_names(self):
        return ['head_cam', 'wrist_l_cam', 'wrist_r_cam', 'overview']

    def rgbd(self, camera):
        if camera not in self.camera_names():
            raise KeyError(camera)
        self.shots += 1
        rgb = bytes(range(WIDTH * HEIGHT * 3))
        depth = numpy.full((HEIGHT, WIDTH), 0.5, dtype='<f4')  # 0.5 m everywhere ...
        depth[0, 0] = 0.0  # ... except one pixel with no reading
        depth[0, 1] = 100.0  # and one beyond what 16 bits of millimetres can hold
        return RgbdShot(camera, WIDTH, HEIGHT, rgb, depth.tobytes(), {}, {}, 1.0)


class FakeLinkWithWorld(FakeLink):
    """A FakeLink that also has a world, as MujocoLink has."""

    def __init__(self, names, world=None):
        super().__init__(names)
        self.world = world

    def sim_world(self):
        return self.world


def make_backend(estopped=False, world=None):
    body = facts.load_body('ffw_sg2')
    link = FakeLinkWithWorld(body.names(), world)
    state = {'estop': estopped}
    return link, MujocoSimBackend(link, estop=lambda: state['estop']), state


@unittest.skipUnless(HAVE_SIMROS, 'needs numpy and a robot_body with robot_body.simros (branch ros-sim)')
class BackendOnAFakeLink(unittest.TestCase):
    def test_the_joint_positions_are_the_links_sample_for_every_profile_joint(self):
        link, backend, _ = make_backend()
        link.positions[JOINT] = 0.25
        link.open()
        positions = backend.joint_positions()
        self.assertEqual(sorted(positions), sorted(facts.load_body('ffw_sg2').names()))
        self.assertEqual(positions[JOINT], 0.25)

    def test_without_a_first_sample_there_are_no_joint_positions(self):
        link, backend, _ = make_backend()
        link.sample = lambda: None
        self.assertIsNone(backend.joint_positions())

    def test_a_trajectory_goes_to_the_link_as_a_goal_and_does_not_block(self):
        from robot_body.simros import TrajectoryPoint
        link, backend, _ = make_backend()
        link.mode = 'hold'  # the goal stays open: a blocking backend would hang here
        started = time.monotonic()
        backend.apply_joint_trajectory(ARM, [JOINT, 'arm_l_joint2'],
                                       [TrajectoryPoint((0.1, 0.2), 1.0), TrajectoryPoint((0.3, 0.4), 2.0)])
        self.assertLess(time.monotonic() - started, 1.0)
        sent = link.wait_for_goal(1.0)
        self.assertEqual((sent.controller, sent.joints), (ARM, [JOINT, 'arm_l_joint2']))
        self.assertEqual([(p.positions, p.time_s) for p in sent.points],
                         [({JOINT: 0.1, 'arm_l_joint2': 0.2}, 1.0), ({JOINT: 0.3, 'arm_l_joint2': 0.4}, 2.0)])

    def test_a_trajectory_the_link_refuses_is_remembered_not_raised(self):
        from robot_body.simros import TrajectoryPoint
        link, backend, _ = make_backend()
        link.refuse = True  # send_trajectory raises LinkError
        with self.assertLogs('aiworker_robot.real', 'WARNING'):
            backend.apply_joint_trajectory(ARM, [JOINT], [TrajectoryPoint((0.1,), 1.0)])  # must not raise into the ROS executor
        self.assertIn('refuses', backend.last_error)

    def test_the_estop_is_the_services_latch(self):
        _, backend, state = make_backend()
        self.assertFalse(backend.estop())
        state['estop'] = True
        self.assertTrue(backend.estop())

    def test_an_estop_that_cannot_be_read_counts_as_latched(self):
        link = FakeLinkWithWorld(['a'])
        backend = MujocoSimBackend(link, estop=lambda: 1 / 0)
        with self.assertLogs('aiworker_robot.real', 'ERROR'):  # said in the log, not swallowed
            self.assertTrue(backend.estop())  # fail safe: nothing moves when the latch is unknown

    def test_without_a_base_odom_and_scan_are_none(self):
        _, backend, _ = make_backend()
        self.assertIsNone(backend.odom())
        self.assertIsNone(backend.scan())


@unittest.skipUnless(HAVE_SIMROS, 'needs numpy and a robot_body with robot_body.simros (branch ros-sim)')
class CamerasOfTheBackend(unittest.TestCase):
    def setUp(self):
        self.world = StubWorld()
        _, self.backend, _ = make_backend(world=self.world)

    def test_rgb_is_height_width_3_uint8(self):
        rgb = self.backend.camera_rgb('wrist_l_cam')
        self.assertEqual((rgb.shape, rgb.dtype), ((HEIGHT, WIDTH, 3), numpy.uint8))
        self.assertEqual(rgb[0, 0].tolist(), [0, 1, 2])  # row-major, top row first, as the world gives it

    def test_depth_is_height_width_uint16_millimetres_with_zero_for_no_reading(self):
        depth = self.backend.camera_depth('wrist_l_cam')
        self.assertEqual((depth.shape, depth.dtype), ((HEIGHT, WIDTH), numpy.uint16))
        self.assertEqual(int(depth[1, 1]), 500)  # 0.5 m
        self.assertEqual(int(depth[0, 0]), 0)  # no reading stays 0
        self.assertEqual(int(depth[0, 1]), 0)  # out of the 16-bit range is no reading, not a wrapped value

    def test_an_unknown_camera_has_no_picture(self):
        self.assertIsNone(self.backend.camera_rgb('nope'))
        self.assertIsNone(self.backend.camera_depth('nope'))

    def test_a_link_without_a_world_has_no_pictures(self):
        _, backend, _ = make_backend(world=None)
        self.assertIsNone(backend.camera_rgb('head_cam'))
        self.assertIsNone(backend.camera_depth('head_cam'))

    def test_the_colour_and_depth_of_one_instant_share_one_render(self):
        self.backend.camera_rgb('wrist_l_cam')
        self.backend.camera_depth('wrist_l_cam')
        self.assertEqual(self.world.shots, 1)
        self.backend.camera_rgb('wrist_r_cam')  # another camera is another render
        self.assertEqual(self.world.shots, 2)


@unittest.skipUnless(HAVE_SIMROS, 'needs numpy and a robot_body with robot_body.simros (branch ros-sim)')
class BackendBehindTheBridge(unittest.TestCase):
    """robot_body's SimRosBridge on a FakeTransport, over the backend: what a ROS node would see."""

    def setUp(self):
        self.body = facts.load_body('ffw_sg2')
        self.link, self.backend, self.state = make_backend(world=StubWorld())
        self.link.mode = 'hold'
        self.transport = FakeTransport()
        self.bridge = SimRosBridge(self.body, self.backend, self.transport)
        self.bridge.start()

    def tick(self, topic):
        """Fire the timer of the stream on `topic` once."""
        stream = next(item for item in self.bridge.streams if item.topic == topic)
        self.bridge.publish_stream(stream)

    def test_joint_states_come_out_in_the_profiles_order_while_somebody_listens(self):
        self.link.positions[JOINT] = 0.5
        self.tick('/joint_states')
        self.assertEqual(self.transport.sent_on('/joint_states'), [])  # nobody subscribed: nothing is made
        self.transport.readers['/joint_states'] = 1
        self.tick('/joint_states')
        (message,) = self.transport.sent_on('/joint_states')
        self.assertEqual(message['name'], self.body.names())
        self.assertEqual(message['position'][self.body.names().index(JOINT)], 0.5)

    def test_every_camera_and_depth_stream_is_a_compressed_image_of_the_right_size(self):
        topics = ['/zed/zed_node/rgb/image_rect_color/compressed', '/camera_left/camera_left/color/image_rect_raw/compressed',
                  '/camera_left/camera_left/depth/image_rect_raw/compressed',
                  '/camera_right/camera_right/depth/image_rect_raw/compressed']
        for topic in topics:
            self.assertEqual(self.transport.publishers[topic][0], 'sensor_msgs/msg/CompressedImage', topic)
            self.transport.readers[topic] = 1
            self.tick(topic)
            (message,) = self.transport.sent_on(topic)
            self.assertIn(message['format'], ('jpeg', 'png'), topic)
            self.assertGreater(len(message['data']), 8, topic)
        depth = self.transport.sent_on(topics[2])[0]
        self.assertEqual(depth['format'], 'png')  # depth is a 16-bit png in millimetres
        self.assertEqual(depth['data'][:8], b'\x89PNG\r\n\x1a\n')

    def test_a_trajectory_on_the_topic_reaches_the_link(self):
        self.transport.deliver(ARM_TOPIC, {'joint_names': [JOINT], 'points': [{'positions': [0.1], 'time_from_start': 1.0}]})
        sent = self.link.wait_for_goal(1.0)
        self.assertEqual((sent.controller, sent.joints, sent.points[0].positions), (ARM, [JOINT], {JOINT: 0.1}))
        self.assertEqual(self.bridge.counters['applied'], 1)

    def test_a_trajectory_outside_the_limits_is_rejected_and_never_reaches_the_link(self):
        self.transport.deliver(ARM_TOPIC, {'joint_names': [JOINT], 'points': [{'positions': [9.0], 'time_from_start': 1.0}]})
        self.assertEqual(self.link.sent, [])
        self.assertIn('outside the profile limits', self.bridge.last_rejection)

    def test_a_trajectory_with_a_nan_or_a_foreign_joint_is_rejected(self):
        for names, value in (([JOINT], math.nan), (['arm_r_joint1'], 0.1)):  # NaN; a joint of the other arm's controller
            self.transport.deliver(ARM_TOPIC, {'joint_names': names, 'points': [{'positions': [value], 'time_from_start': 1.0}]})
        self.assertEqual(self.link.sent, [])
        self.assertEqual(self.bridge.counters['rejected'], 2)

    def test_under_the_estop_no_trajectory_is_taken(self):
        self.state['estop'] = True
        self.transport.deliver(ARM_TOPIC, {'joint_names': [JOINT], 'points': [{'positions': [0.1], 'time_from_start': 1.0}]})
        self.assertEqual(self.link.sent, [])
        self.assertIn('emergency stop', self.bridge.last_rejection)

    def test_the_estop_state_is_published_on_the_estop_topic(self):
        self.transport.readers['/estop/state'] = 1
        self.state['estop'] = True
        self.tick('/estop/state')
        self.assertEqual(self.transport.sent_on('/estop/state'), [{'data': '{"estopped": true}'}])

    def test_rule_r14_is_proven_for_this_profile_and_backend(self):
        self.assertEqual(r14_problems(self.body, self.backend), [])


class _BaseStubLink(FakeLinkWithWorld):
    """A link as BA1's BaseLink makes it: has_base(), base_pose() -> BaseState, scan() -> BaseScan."""

    def has_base(self):
        return True

    def base_pose(self):
        return SimpleNamespace(x=1.0, y=2.0, yaw=0.5, vx=0.1, vy=0.0, wz=0.2, stamp=1.0, blocked='')

    def scan(self):
        return SimpleNamespace(ranges=(1.0, 2.0, 3.0), angle_min=-1.0, angle_increment=1.0, range_min=0.05,
                               range_max=20.0, stamp=1.0, frame='base_link')


@unittest.skipUnless(HAVE_SIMROS, 'needs numpy and a robot_body with robot_body.simros (branch ros-sim)')
class OdomAndScanFromABaseLink(unittest.TestCase):
    """BA1's base link plugs in through two small functions of sim_ros_backend.py (base_odom, base_scan)."""

    def test_a_link_with_a_base_gives_odom_and_scan_in_the_bridges_types(self):
        backend = MujocoSimBackend(_BaseStubLink(['a']))
        self.assertEqual(backend.odom(), Odom(1.0, 2.0, 0.5, 0.1, 0.0, 0.2))
        self.assertEqual(backend.scan(), Scan(-1.0, 1.0, 0.05, 20.0, (1.0, 2.0, 3.0)))

    def test_a_base_that_has_not_reported_yet_gives_none(self):
        link = _BaseStubLink(['a'])
        link.base_pose = lambda: None
        link.scan = lambda: None
        backend = MujocoSimBackend(link)
        self.assertIsNone(backend.odom())
        self.assertIsNone(backend.scan())


@unittest.skipUnless(HAVE_SIMROS and HAVE_SIM, 'needs the sim python (mujoco), the robot model and robot_body.simros')
class BackendOnMuJoCo(unittest.TestCase):
    """The SG2 in MuJoCo behind the backend: one link and one scene for the whole class (compiling takes seconds)."""

    @classmethod
    def setUpClass(cls):
        from aiworker_robot.real.mujoco_link import MujocoLink
        cls.body = facts.load_body('ffw_sg2')
        cls.link = MujocoLink(load_real_profile('ffw_sg2'))
        cls.link.open()
        cls.addClassCleanup(cls.link.close)
        cls.backend = MujocoSimBackend(cls.link)

    def test_a_trajectory_moves_the_sim_in_sim_time(self):
        from robot_body.simros import TrajectoryPoint
        target = 0.3
        self.backend.apply_joint_trajectory(ARM, [JOINT], [TrajectoryPoint((target,), 0.5)])
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and abs(self.backend.joint_positions()[JOINT] - target) > 0.01:
            time.sleep(0.05)
        self.assertAlmostEqual(self.backend.joint_positions()[JOINT], target, delta=0.02)
        self.backend.apply_joint_trajectory(ARM, [JOINT], [TrajectoryPoint((0.0,), 0.5)])  # back, for the next test
        time.sleep(0.8)

    def test_the_joint_positions_hold_every_profile_joint(self):
        self.assertEqual(sorted(self.backend.joint_positions()), sorted(self.body.names()))

    def test_a_time_of_zero_is_refused_by_the_link_and_remembered(self):
        from robot_body.simros import TrajectoryPoint
        with self.assertLogs('aiworker_robot.real', 'WARNING'):
            self.backend.apply_joint_trajectory(ARM, [JOINT], [TrajectoryPoint((0.1,), 0.0)])
        self.assertIn('time', self.backend.last_error)

    def test_every_profile_camera_gives_a_640x480_colour_picture(self):
        for camera in ('head_cam', 'wrist_l_cam', 'wrist_r_cam'):
            rgb = self.backend.camera_rgb(camera)
            self.assertEqual((rgb.shape, rgb.dtype), ((480, 640, 3), numpy.uint8), camera)

    def test_the_wrist_cameras_give_a_uint16_depth_in_millimetres(self):
        for camera in ('wrist_l_cam', 'wrist_r_cam'):
            depth = self.backend.camera_depth(camera)
            self.assertEqual((depth.shape, depth.dtype), ((480, 640), numpy.uint16), camera)
            self.assertGreater(int((depth > 0).sum()), 0, camera)  # the camera sees something of the scene
            self.assertLess(int(depth.max()), 30000, camera)  # millimetres of a room, not metres

    def test_the_estop_is_not_latched_by_default_and_the_base_of_ba1_gives_odom_and_scan(self):
        self.assertFalse(self.backend.estop())
        self.assertIsNotNone(self.backend.odom())  # BA1's kinematic base reports its pose
        self.assertEqual(len(self.backend.scan().ranges), 960)  # and the fake lidar sweep

    def test_rule_r14_is_proven_on_the_real_backend_too(self):
        self.assertEqual(r14_problems(self.body, self.backend), [])


if __name__ == '__main__':
    unittest.main()
