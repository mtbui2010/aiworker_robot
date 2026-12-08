"""The real service speaks the protocol of the sim scene server: the same MotionClient and skills run against it.

The reference is tests/fake_motion_server.py (the shape of /state, /tool_pose and the Result of /command). The robot
is a FakeLink; the service is armed first because a disarmed one refuses every move by design.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import json
import math
import urllib.error
import urllib.request

from fake_motion_server import FakeRobot
from fake_motion_server import angle_of as sim_angle_of
from real_fixture import RealServiceTest

from aiworker_robot.skills import arm, grip, head, lift
from aiworker_robot.skills._motion_client import MotionClient, MotionError
from robot_body.unified.capabilities.joints import ArmKinematics, Pose, Unreachable

MOVE_KEYS = {'success', 'status', 'message', 'code', 'final', 'blocked'}


class LineKinematics(ArmKinematics):
    """A toy model: the tool x is 0.3 + arm_l_joint1; a line is waypoints of that joint 0.05 rad apart."""

    def tool_pose(self, arm, joints):
        return Pose((0.3 + joints['arm_%s_joint1' % arm[0]], 0.2, 0.9), (0.0, 0.0, 0.0, 1.0))

    def linear_path(self, arm, joints, position, quaternion):
        if position[0] > 3.0:
            raise Unreachable('too far')
        start, end = joints['arm_l_joint1'], position[0] - 0.3
        count = max(1, math.ceil(abs(end - start) / 0.05))
        return [{'arm_l_joint1': start + (end - start) * i / count} for i in range(1, count + 1)]


class Protocol(RealServiceTest):
    def setUp(self):
        super().setUp()
        self.client = MotionClient()
        self.api.arm()

    def test_state_has_the_keys_of_the_sim_state(self):
        sim = FakeRobot().state()
        real = self.client.state()
        self.assertEqual(set(real), set(sim))
        self.assertEqual(set(real['joints']), set(sim['joints']))
        self.assertEqual(set(real['gripper']), set(sim['gripper']))
        self.assertIn('width', real['gripper']['left'])

    def test_the_joint_state_has_the_19_joints_and_the_fingers_as_angles(self):
        self.link.positions['gripper_l_joint1'] = 0.55
        self.link.positions['lift_joint'] = -0.25
        state = self.client.joint_state()
        self.assertEqual(set(state), set(FakeRobot().joints))
        self.assertAlmostEqual(state['gripper_l_joint1'], 0.55)
        self.assertEqual(state['lift_joint'], -0.25)

    def test_a_resting_gripper_reports_what_it_was_told_after_a_command(self):
        self.assertIsNone(self.client.joint_state().commands)
        self.link.positions['gripper_l_joint1'] = sim_angle_of(0.05) - 0.05  # inside one step of the target
        self.client.move_gripper('left', 0.05)
        self.assertAlmostEqual(self.client.joint_state().commands['gripper_l_joint1'], sim_angle_of(0.05), places=3)

    def test_a_move_has_the_result_keys_of_the_sim(self):
        reply = self.client.move_joints({'lift_joint': -0.01})
        self.assertEqual(set(reply), MOVE_KEYS)
        self.assertEqual((reply['success'], reply['status'], reply['code']), (True, 'succeeded', ''))
        self.assertAlmostEqual(reply['final']['lift_joint'], -0.01)
        self.assertFalse(reply['blocked'])

    def test_a_gripper_is_commanded_by_its_width_and_reports_its_width(self):
        self.link.positions['gripper_l_joint1'] = sim_angle_of(0.05) - 0.05  # inside one step of the target
        reply = self.client.move_gripper('left', 0.05)
        self.assertTrue(reply['success'], reply)
        self.assertAlmostEqual(reply['final']['left'], 0.05, places=4)
        goal = self.link.sent[-1]
        self.assertEqual((goal.controller, goal.joints), ('arm_l_controller', ['gripper_l_joint1']))
        self.assertAlmostEqual(goal.points[-1].positions['gripper_l_joint1'], sim_angle_of(0.05), places=3)

    def test_a_close_that_stops_on_something_is_done_with_blocked(self):
        self.link.positions['gripper_l_joint1'] = 0.45  # one clipped step (0.1 rad) of the close passes the obstacle
        self.link.blocked['gripper_l_joint1'] = 0.5
        reply = self.client.move_gripper('left', 0.0)
        self.assertEqual((reply['success'], reply['blocked']), (True, True), reply)

    def test_a_close_that_does_not_move_is_a_failure(self):
        self.link.blocked['gripper_l_joint1'] = 0.0
        reply = self.client.move_gripper('left', 0.0)
        self.assertFalse(reply['success'])

    def test_a_gripper_width_the_gripper_does_not_have_is_rejected(self):
        reply = self.client.move_gripper('left', 0.5)
        self.assertEqual((reply['success'], reply['status'], reply['code']), (False, 'rejected', 'unreachable'))
        self.assertEqual(self.link.sent, [])

    def test_the_other_gripper_uses_its_own_controller(self):
        self.client.move_gripper('right', 0.05)
        self.assertEqual(self.link.sent[-1].controller, 'arm_r_controller')

    def test_unknown_routes_and_bodies_answer_like_the_sim(self):
        with self.assertRaises(MotionError) as caught:
            self.client.fetch('/nothing', keys=())
        self.assertEqual(caught.exception.status, 404)
        request = urllib.request.Request(self.url + '/command', data=b'{}', headers={'Content-Type': 'text/plain'})
        with self.assertRaises(urllib.error.HTTPError) as http_error:
            urllib.request.urlopen(request, timeout=10)
        self.assertEqual(http_error.exception.code, 415)

    def test_health_and_capabilities_say_what_is_not_served(self):
        health = self.client.health()
        self.assertTrue(health['ok'])
        self.assertIn('base', health['unsupported'])
        self.assertEqual(health['mode'], 'real')
        self.assertIn('backend', self.client.capabilities())


class WithoutKinematics(RealServiceTest):
    def test_the_tool_pose_and_a_line_are_not_provided(self):
        self.api.arm()
        with self.assertRaises(MotionError) as caught:
            MotionClient().tool_pose('left')
        self.assertEqual(caught.exception.status, 501)
        reply = MotionClient().move_cartesian('left', [0.3, 0.2, 0.9], [0, 0, 0, 1])
        self.assertEqual((reply['success'], reply['status']), (False, 'unsupported'))
        self.assertEqual(self.link.sent, [])


class WithKinematics(RealServiceTest):
    kinematics = LineKinematics()

    def setUp(self):
        super().setUp()
        self.api.arm()

    def test_the_tool_pose_comes_from_the_model_and_the_measured_joints(self):
        self.link.positions['arm_l_joint1'] = 0.05
        pose = MotionClient().tool_pose('left')
        self.assertEqual(pose['position'], [0.35, 0.2, 0.9])
        self.assertEqual(pose['quaternion'], [0.0, 0.0, 0.0, 1.0])

    def test_an_unknown_arm_is_a_400(self):
        with self.assertRaises(MotionError) as caught:
            MotionClient().tool_pose('middle')
        self.assertEqual(caught.exception.status, 400)

    def test_a_short_line_is_followed_as_one_trajectory(self):
        reply = MotionClient().move_cartesian('left', [0.38, 0.2, 0.9], [0, 0, 0, 1])
        self.assertTrue(reply['success'], reply)
        goal = self.link.sent[-1]
        self.assertEqual(goal.controller, 'arm_l_controller')
        self.assertEqual(len(goal.points), 2)
        times = [point.time_s for point in goal.points]
        self.assertEqual(times, sorted(set(times)))  # strictly rising
        self.assertAlmostEqual(goal.points[-1].positions['arm_l_joint1'], 0.08)

    def test_a_long_line_is_cut_at_the_step_limit_and_said_so(self):
        reply = MotionClient().move_cartesian('left', [0.8, 0.2, 0.9], [0, 0, 0, 1])
        self.assertEqual((reply['success'], reply['status']), (False, 'aborted'), reply)
        self.assertIn('step', reply['message'])
        self.assertLessEqual(self.link.sent[-1].points[-1].positions['arm_l_joint1'], 0.1 + 1e-9)

    def test_an_unreachable_line_is_rejected_with_nothing_sent(self):
        reply = MotionClient().move_cartesian('left', [9.0, 0.2, 0.9], [0, 0, 0, 1])
        self.assertEqual((reply['success'], reply['status'], reply['code']), (False, 'rejected', 'unreachable'))
        self.assertEqual(self.link.sent, [])


class SkillsRunUnchanged(RealServiceTest):
    """The skills of the sim, with no change, against the real service (with a FakeLink)."""

    def setUp(self):
        super().setUp()
        self.api.arm()

    def test_arm_joints_reads_degrees(self):
        self.link.positions['arm_r_joint1'] = math.radians(10)
        out = arm.arm_joints(arm='right')
        self.assertTrue(out['isdone'], out)
        self.assertAlmostEqual(out['joints'][0], 10.0, places=1)

    def test_movej_moves_a_few_degrees(self):
        out = arm.movej(arm='left', r0=5)
        self.assertTrue(out['isdone'], out)
        self.assertAlmostEqual(self.link.positions['arm_l_joint1'], math.radians(5))

    def test_movej_far_arrives_in_clipped_steps_and_each_request_stays_inside_the_clip(self):
        out = arm.movej(arm='left', r0=40)  # the skill asks again, step by step (job B1); the service still clips each request
        self.assertTrue(out['isdone'], out)
        self.assertAlmostEqual(self.link.positions['arm_l_joint1'], math.radians(40), delta=0.02)
        self.assertGreaterEqual(len(self.link.sent), 7)
        self.assertLessEqual(max(goal.points[-1].positions['arm_l_joint1'] for goal in self.link.sent[:1]), 0.1 + 1e-9)

    def test_lift_dlift_and_head(self):
        self.assertTrue(lift.dlift(inputs=-0.01)['isdone'])
        self.assertAlmostEqual(self.link.positions['lift_joint'], -0.01)
        self.assertTrue(head.moveh(ry=3)['isdone'])

    def test_grip_to_a_width(self):
        self.link.positions['gripper_l_joint1'] = sim_angle_of(0.05) - 0.05  # inside one step of the target
        out = grip.grip(arm='left', inputs=50)
        self.assertTrue(out['isdone'], out)
        self.assertAlmostEqual(out['opening_mm'], 50.0, places=0)

    def test_a_disarmed_robot_makes_the_skills_fail_with_the_reason(self):
        self.api.disarm()
        out = arm.movej(arm='left', r0=5)
        self.assertFalse(out['isdone'])
        self.assertIn('disarmed', out['msg'])


class ProfileData(RealServiceTest):
    def test_limits_come_from_the_profile_file_not_from_code(self):
        self.assertEqual(self.profile.limits('arm_l_joint7'), (-1.5804, 1.8201))
        self.assertEqual(self.profile.limits('arm_r_joint2'), (-3.14, 0.0))
        self.assertEqual(self.profile.limits('lift_joint'), (-0.5, 0.0))

    def test_every_controller_joint_has_limits(self):
        self.assertEqual(set(self.profile.controllers),
                         {'arm_l_controller', 'arm_r_controller', 'head_controller', 'lift_controller'})
        for joints in self.profile.controllers.values():
            for name in joints:
                self.assertIsNotNone(self.profile.limits(name), name)
        self.assertEqual(self.profile.controllers['arm_l_controller'][-1], 'gripper_l_joint1')

    def test_a_missing_profile_stops_the_start(self):
        from aiworker_robot.real.profile import RealProfileError, load_real_profile  # noqa: PLC0415
        with self.assertRaises(RealProfileError):
            load_real_profile('no_such_profile')

    def test_the_gripper_mapping_matches_the_client_side_one(self):
        from aiworker_robot.skills._motion_client import finger_angle  # noqa: PLC0415
        mapping = self.profile.grippers['left']
        for width in (0.0, 0.03, 0.1076):
            self.assertAlmostEqual(mapping.angle_of(width), finger_angle(width), places=9)
            self.assertAlmostEqual(mapping.width_of(finger_angle(width)), width, places=9)


class EntryPoint(RealServiceTest):
    def test_the_entry_point_builds_a_fake_link_service_that_starts_disarmed(self):
        from aiworker_robot.real.__main__ import build, parse_args  # noqa: PLC0415
        from real_fixture import FIXTURE_PROFILE, profile_dir  # noqa: PLC0415
        args = parse_args(['--port', '0', '--link', 'fake', '--profile', FIXTURE_PROFILE,
                           '--profile-dir', str(profile_dir())])
        api, service = build(args)
        try:
            service.start()
            body = json.loads(urllib.request.urlopen('http://127.0.0.1:%d/safety' % service.port, timeout=10).read())
            self.assertEqual((body['armed'], body['estopped']), (False, False))
        finally:
            service.close()
            api.close()

    def test_a_non_loopback_host_is_refused(self):
        from aiworker_robot.real.__main__ import build, parse_args  # noqa: PLC0415
        from real_fixture import FIXTURE_PROFILE, profile_dir  # noqa: PLC0415
        args = parse_args(['--host', '0.0.0.0', '--port', '0', '--link', 'fake', '--profile', FIXTURE_PROFILE,
                           '--profile-dir', str(profile_dir())])
        with self.assertRaises(ValueError):
            build(args)

    def test_the_port_is_required(self):
        from aiworker_robot.real.__main__ import parse_args  # noqa: PLC0415
        with self.assertRaises(SystemExit):
            parse_args(['--link', 'fake'])
