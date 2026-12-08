"""Job AB: the BG2 sim's ROS bridge over robot_body's generic MujocoSimBackend, on the service's OWN RobotAPI (one e-stop latch).

Checked against a FakeTransport (no ROS): on robot_body's fake driver everywhere, and on the real BG2 in MuJoCo (sim python and the
robot model only). The bridge publishes exactly the profile's topics, a joint_trajectory moves the sim through the API (limits, e-stop
and the background scene's refusal apply), and rule R14's proof `r14_problems(profile, backend) == []` holds. Needs robot_body with
`simros` and its adapters (branch ros-all); without it: skip.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import sys
import time
import unittest
from pathlib import Path

os.environ.setdefault('MUJOCO_GL', 'egl')  # headless rendering; set before mujoco is imported
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'sim' / 'scripts'))  # scene_loader

from aiworker_robot import profile as facts

try:
    import numpy
    from robot_body.simros import FakeTransport, SimRosBridge, expected_commands, expected_topics, r14_problems
    from robot_body.unified.api import RobotAPI
    from robot_body.unified.declaration import load_declaration
    from robot_body.unified.fake import FakeDriver
    HAVE_SIMROS = True
except ImportError:  # no numpy, or a robot_body without the simros package
    HAVE_SIMROS = False

from aiworker_robot import sim_ros  # noqa: E402  (imports without ROS or robot_body.simros: it says ROS: off then)

try:
    import mujoco  # noqa: F401
    import scene_loader
    HAVE_SIM = scene_loader.models_available()
except ImportError:  # the system python has no mujoco
    HAVE_SIM = False

ROOT = Path(__file__).resolve().parents[1]
ARM_TOPIC = '/arm_l_controller/joint_trajectory'
JOINT = 'arm_l_joint1'
JOINT_STATES = '/joint_states'
ESTOP = '/estop/state'


def trajectory(joint, value, seconds=1.0):
    """The dict a JointTrajectory message crosses the transport as."""
    return {'joint_names': [joint], 'points': [{'positions': [value], 'time_from_start': seconds}]}


def declaration():
    return load_declaration(ROOT / 'robot.yaml', 'ffw_bg2', 'mujoco')


def wait_for(condition, seconds=15.0):
    """True once condition() is true, polled every 50 ms."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.05)
    return condition()


@unittest.skipUnless(HAVE_SIMROS, 'needs numpy and a robot_body with the simros adapters (branch ros-all)')
class BridgeOnTheFakeDriver(unittest.TestCase):
    def setUp(self):
        self.body = facts.load_body('ffw_bg2')
        self.api = RobotAPI(declaration(), FakeDriver(declaration()))
        self.addCleanup(self.api.close)
        self.backend = sim_ros.make_backend(self.api, self.body, background=False)  # inline: the call returns when the robot is done
        self.transport = FakeTransport()
        self.bridge = SimRosBridge(self.body, self.backend, self.transport)
        self.bridge.start()

    def test_the_topics_published_are_the_profiles_contract_and_nothing_else(self):
        self.assertEqual(self.bridge.published_topics(), expected_topics(self.body))
        self.assertEqual(set(self.transport.subscriptions), set(expected_commands(self.body)))

    def test_a_trajectory_over_the_transport_moves_the_sim(self):
        self.transport.deliver(ARM_TOPIC, trajectory(JOINT, 0.2))
        self.assertEqual(self.backend.last_problem, '')
        self.assertAlmostEqual(self.api.state()['joints'][JOINT], 0.2, delta=0.02)

    def test_a_trajectory_outside_the_profile_limits_is_rejected_before_the_sim(self):
        self.transport.deliver(ARM_TOPIC, trajectory(JOINT, 99.0))
        self.assertIn('outside the profile limits', self.bridge.last_rejection)
        self.assertAlmostEqual(self.api.state()['joints'][JOINT], 0.0, delta=0.001)

    def test_the_estop_of_the_service_api_is_the_one_the_ros_side_sees(self):
        self.api.estop()  # pressed on the very API the HTTP door serves
        self.assertTrue(self.backend.estop())
        self.transport.deliver(ARM_TOPIC, trajectory(JOINT, 0.2))
        self.assertIn('emergency stop', self.bridge.last_rejection)
        self.assertAlmostEqual(self.api.state()['joints'][JOINT], 0.0, delta=0.001)

    def test_the_estop_state_topic_follows_the_latch_to_a_reader(self):
        self.transport.readers[ESTOP] = 1
        topic_timers = [tick for _period, tick in self.transport.timers]
        for tick in topic_timers:
            tick()
        self.assertEqual(self.transport.sent_on(ESTOP)[-1], {'data': '{"estopped": false}'})
        self.api.estop()
        for tick in topic_timers:
            tick()
        self.assertEqual(self.transport.sent_on(ESTOP)[-1], {'data': '{"estopped": true}'})

    def test_the_joint_states_hold_all_19_joints_in_the_profile_order(self):
        self.transport.readers[JOINT_STATES] = 1
        for _period, tick in self.transport.timers:
            tick()
        sent = self.transport.sent_on(JOINT_STATES)[-1]
        self.assertEqual(sent['name'], self.body.names())
        self.assertEqual(len(sent['position']), 19)

    def test_rule_r14_is_proven_on_this_backend(self):
        self.assertEqual(r14_problems(self.body, self.backend), [])

    def test_rule_r14_is_proven_on_a_backend_with_no_sim_too(self):
        self.assertEqual(r14_problems(self.body, sim_ros.make_backend(None, self.body)), [])


@unittest.skipUnless(HAVE_SIMROS and HAVE_SIM, 'needs the sim python (mujoco), the robot model and robot_body.simros')
class BridgeOnTheBg2InMuJoCo(unittest.TestCase):
    """The BG2 in MuJoCo behind the service's API (one driver for the class: compiling the scene takes seconds)."""

    @classmethod
    def setUpClass(cls):
        from aiworker_robot.mujoco_driver import AiworkerMujocoDriver
        cls.declaration = declaration()
        cls.driver = AiworkerMujocoDriver(cls.declaration, scene='workbench_pick_place', motion=True)
        cls.addClassCleanup(cls.driver.close)
        cls.api = RobotAPI(cls.declaration, cls.driver)
        cls.addClassCleanup(cls.api.close)
        cls.body = facts.load_body('ffw_bg2')
        cls.backend = sim_ros.make_backend(cls.api, cls.body)
        cls.addClassCleanup(cls.backend.close)

    def test_a_trajectory_moves_the_sim_to_the_target(self):
        self.transport = FakeTransport()
        SimRosBridge(self.body, self.backend, self.transport).start()
        self.transport.deliver(ARM_TOPIC, trajectory(JOINT, 0.3, 0.5))
        self.assertTrue(wait_for(lambda: abs(self.api.state()['joints'][JOINT] - 0.3) < 0.02), self.backend.last_problem)
        self.transport.deliver(ARM_TOPIC, trajectory(JOINT, 0.0, 0.5))  # back, for the next test
        self.assertTrue(wait_for(lambda: abs(self.api.state()['joints'][JOINT]) < 0.02))

    def test_every_camera_gives_a_640x480_colour_picture_the_overview_too(self):
        for camera in ('head_cam', 'wrist_l_cam', 'wrist_r_cam', 'overview'):
            rgb = self.backend.camera_rgb(camera)
            self.assertEqual((rgb.shape, rgb.dtype), ((480, 640, 3), numpy.uint8), camera)

    def test_the_wrist_cameras_give_a_uint16_depth_in_millimetres(self):
        for camera in ('wrist_l_cam', 'wrist_r_cam'):
            depth = self.backend.camera_depth(camera)
            self.assertEqual((depth.shape, depth.dtype), ((480, 640), numpy.uint16), camera)
            self.assertGreater(int((depth > 0).sum()), 0, camera)  # the camera sees something of the scene
            self.assertLess(int(depth.max()), 30000, camera)  # millimetres of a room, not metres

    def test_the_joint_positions_hold_every_profile_joint_the_fingers_too(self):
        self.assertEqual(sorted(self.backend.joint_positions()), sorted(self.body.names()))

    def test_there_is_no_base_so_no_odom_and_no_scan(self):
        self.assertIsNone(self.backend.odom())
        self.assertIsNone(self.backend.scan())

    def test_the_published_images_are_compressed_and_only_for_a_reader(self):
        transport = FakeTransport()
        SimRosBridge(self.body, self.backend, transport).start()
        for _period, tick in transport.timers:
            tick()
        self.assertEqual(transport.published, [])  # nobody listens: nothing is rendered or sent
        topic = '/zed/zed_node/rgb/image_rect_color/compressed'
        transport.readers[topic] = 1
        for _period, tick in transport.timers:
            tick()
        sent = transport.sent_on(topic)
        self.assertEqual((len(sent), sent[0]['frame_id'], sent[0]['format'] in ('jpeg', 'png')), (1, 'head_cam', True))

    def test_rule_r14_is_proven_on_the_real_backend_too(self):
        self.assertEqual(r14_problems(self.body, self.backend), [])


@unittest.skipUnless(HAVE_SIMROS and HAVE_SIM, 'needs the sim python (mujoco), the robot model and robot_body.simros')
class BackgroundSceneCannotBeCommanded(unittest.TestCase):
    """MOTION=0 serves cameras only: a ROS trajectory is refused by the API, the robot stays where it is."""

    def test_a_trajectory_on_a_background_scene_moves_nothing_and_says_why(self):
        from aiworker_robot.mujoco_driver import AiworkerMujocoDriver
        driver = AiworkerMujocoDriver(declaration(), scene='workbench_pick_place', motion=False)
        self.addCleanup(driver.close)
        api = RobotAPI(declaration(), driver)
        self.addCleanup(api.close)
        body = facts.load_body('ffw_bg2')
        backend = sim_ros.make_backend(api, body, background=False)
        transport = FakeTransport()
        SimRosBridge(body, backend, transport).start()
        before = dict(backend.joint_positions()) if backend.joint_positions() else {}
        transport.deliver(ARM_TOPIC, trajectory(JOINT, 0.3, 0.5))
        self.assertNotEqual(backend.last_problem, '')
        self.assertEqual(dict(backend.joint_positions()), before)  # nothing moved


if __name__ == '__main__':
    unittest.main()
