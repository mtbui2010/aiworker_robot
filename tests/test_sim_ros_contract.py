"""Job C2: the SG2 profile's ROS contract and the dashboard connections cannot drift apart.

Owner decision (2026-12-08): the SG2 sim publishes ROS like the real robot (robot_body rule R14, docs/simros.md). What it publishes is
declared in profile/ffw_sg2.yaml (`contract` keys and `cameras`), the topics measured on the robot on 2026-12-08; what the dashboard
subscribes to is configs/site_connections.yaml. Both must name the same topics with the same message types. Pure data: no ROS, no sim.
Needs robot_body with the `simros` package (branch ros-sim); without it these tests skip.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import unittest

from aiworker_robot import profile as facts
from aiworker_robot import site_connections

try:
    from robot_body.simros import expected_commands, expected_topics
    HAVE_SIMROS = True
except ImportError:  # a robot_body without the simros package
    HAVE_SIMROS = False

CAMERA_TOPICS = {  # profile camera -> the robot's colour topic (topic list read on 2026-12-08)
    'head_cam': '/zed/zed_node/rgb/image_rect_color',
    'wrist_l_cam': '/camera_left/camera_left/color/image_rect_raw',
    'wrist_r_cam': '/camera_right/camera_right/color/image_rect_raw',
}
DEPTH_TOPICS = {
    'wrist_l_cam': '/camera_left/camera_left/depth/image_rect_raw',
    'wrist_r_cam': '/camera_right/camera_right/depth/image_rect_raw',
}
NOT_A_CONNECTION = {'/estop/state', '/tf'}  # published for the agent and tf listeners; the dashboard has no tile for them


class ProfileDeclaresTheContract(unittest.TestCase):
    def setUp(self):
        self.body = facts.load_body('ffw_sg2')

    def fact(self, key):
        return self.body.contract[key]

    def test_the_topics_are_the_ones_measured_on_the_robot(self):
        for key, topic in (('joint_states_topic', '/joint_states'), ('odom_topic', '/odom'), ('scan_topic', '/scan'),
                           ('estop_topic', '/estop/state')):
            self.assertEqual(self.fact(key).value, topic, key)
            self.assertEqual(self.fact(key).source, 'sourced', key)
            self.assertIn('2026-12-08', self.fact(key).ref, key)

    def test_the_rates_are_the_owners(self):
        for key, hz in (('joint_states_hz', 100), ('odom_hz', 100), ('scan_hz', 30), ('camera_hz', 10)):
            self.assertEqual(self.fact(key).value, hz, key)

    def test_the_cameras_have_the_robots_colour_topics_and_a_size(self):
        self.assertEqual({cam.name: cam.topic.value for cam in self.body.cameras}, CAMERA_TOPICS)
        for cam in self.body.cameras:
            self.assertEqual(cam.topic.source, 'sourced', cam.name)
            self.assertEqual(list(cam.size_wh.value), [640, 480], cam.name)
            self.assertEqual(cam.size_wh.source, 'assumed', cam.name)  # not measured on the robot
            self.assertIn('not measured', cam.size_wh.ref, cam.name)

    def test_the_depth_topics_are_the_wrist_realsenses(self):
        fact = self.fact('depth_topics')
        self.assertEqual(fact.value, DEPTH_TOPICS)
        self.assertEqual(fact.source, 'sourced')
        self.assertNotIn('head_cam', fact.value)  # the ZED publishes no depth topic

    def test_the_four_controllers_and_their_joints_are_there(self):
        self.assertEqual(sorted(self.fact('controllers').value),
                         ['arm_l_controller', 'arm_r_controller', 'head_controller', 'lift_controller'])


@unittest.skipUnless(HAVE_SIMROS, 'needs a robot_body with robot_body.simros (branch ros-sim)')
class ContractEqualsConnections(unittest.TestCase):
    """The topics the sim publishes (profile) and the ones the dashboard reads (site_connections.yaml) are the same."""

    def setUp(self):
        self.body = facts.load_body('ffw_sg2')
        self.published = expected_topics(self.body)  # {topic: message type}
        self.common = site_connections.common_entries()  # {connection: {topic, interface, ...}}
        self.connection_types = {entry['topic']: entry['interface'] for entry in self.common.values()}

    def test_every_connection_is_published_with_the_same_message_type(self):
        for name, entry in self.common.items():
            self.assertIn(entry['topic'], self.published, '%s is read by the dashboard but the sim does not publish it' % name)
            self.assertEqual(self.published[entry['topic']], entry['interface'], name)

    def test_everything_published_is_a_connection_except_the_estop_and_tf(self):
        extra = set(self.published) - set(self.connection_types)
        self.assertEqual(extra, NOT_A_CONNECTION)

    def test_the_connection_topics_are_the_contract_topics_exactly(self):
        self.assertEqual(set(self.connection_types), set(self.published) - NOT_A_CONNECTION)

    def test_the_overview_camera_is_sim_only_and_not_published(self):
        overview = site_connections.sim_only_entries()['overview']['topic']
        self.assertNotIn(overview, self.published)  # the real robot has no such camera

    def test_the_sim_takes_the_joint_trajectory_topic_of_every_controller(self):
        self.assertEqual(expected_commands(self.body), {
            '/arm_l_controller/joint_trajectory': 'trajectory_msgs/msg/JointTrajectory',
            '/arm_r_controller/joint_trajectory': 'trajectory_msgs/msg/JointTrajectory',
            '/head_controller/joint_trajectory': 'trajectory_msgs/msg/JointTrajectory',
            '/lift_controller/joint_trajectory': 'trajectory_msgs/msg/JointTrajectory',
        })


if __name__ == '__main__':
    unittest.main()
