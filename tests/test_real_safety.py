"""The safety layer of the real robot service, on a FakeLink: nothing here can reach a robot.

Disarmed at start, every move refused while disarmed, step clip, speed limit, stale state and lost link disarm,
stop and disarm cancel the running goal, the e-stop latches (also across a restart), limits come from the profile.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import json
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

from real_fixture import RealServiceTest

from aiworker_robot.real.link import FakeLink, LinkError, TrajectoryPoint
from aiworker_robot.real.service import RealService
from aiworker_robot.skills._motion_client import MotionClient, MotionError


def http(url, path, body=None):
    """(status, decoded JSON) of one request; a POST sends `body` as JSON."""
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url + path, data=data, headers={'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(request, timeout=10) as reply:
            return reply.status, json.loads(reply.read())
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read())


class Armed(RealServiceTest):
    """Base of the tests that need an armed service."""

    def setUp(self):
        super().setUp()
        self.client = MotionClient()
        self.assertTrue(self.api.arm()['success'])

    def sent_positions(self, index=-1):
        return self.link.sent[index].points[-1].positions


class StartAndDisarmed(RealServiceTest):
    def test_the_service_starts_disarmed_and_not_estopped(self):
        status, body = http(self.url, '/safety')
        self.assertEqual(status, 200)
        self.assertEqual((body['armed'], body['estopped'], body['stale'], body['link']), (False, False, False, 'ok'))
        self.assertEqual((body['step_limit_rad'], body['max_speed_rad_s']), (0.1, 0.3))

    def test_every_move_is_refused_while_disarmed_and_nothing_is_sent(self):
        client = MotionClient()
        for result in (client.move_joints({'lift_joint': -0.01}), client.move_gripper('left', 0.05),
                       client.move_joints({'head_joint1': 0.01})):
            self.assertEqual((result['success'], result['status']), (False, 'rejected'), result)
            self.assertIn('disarmed', result['message'])
        self.assertEqual(self.link.sent, [])

    def test_a_move_after_disarm_is_refused_again(self):
        self.api.arm()
        self.assertTrue(self.api.disarm()['success'])
        result = MotionClient().move_joints({'lift_joint': -0.01})
        self.assertEqual((result['success'], result['status']), (False, 'rejected'))
        self.assertEqual(self.link.sent, [])

    def test_arm_and_disarm_over_http(self):
        self.assertEqual(http(self.url, '/arm', {})[1]['success'], True)
        self.assertTrue(http(self.url, '/safety')[1]['armed'])
        self.assertEqual(http(self.url, '/disarm', {})[1]['success'], True)
        self.assertFalse(http(self.url, '/safety')[1]['armed'])

    def test_arm_needs_the_json_content_type(self):
        request = urllib.request.Request(self.url + '/arm', data=b'{}', headers={'Content-Type': 'text/plain'})
        with self.assertRaises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(request, timeout=10)
        self.assertEqual(caught.exception.code, 415)
        self.assertFalse(self.api.safety()['armed'])

    def test_a_page_of_another_site_cannot_arm(self):
        request = urllib.request.Request(self.url + '/arm', data=b'{}', headers={
            'Content-Type': 'application/json', 'Origin': 'http://evil.example'})
        with self.assertRaises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(request, timeout=10)
        self.assertEqual(caught.exception.code, 403)
        self.assertFalse(self.api.safety()['armed'])

    def test_the_service_only_binds_loopback(self):
        with self.assertRaises(ValueError):
            RealService(self.api, '0.0.0.0', 0)


class StepAndSpeed(Armed):
    def test_a_big_joint_step_is_clipped_to_the_step_limit_and_said_so(self):
        result = self.client.move_joints({'arm_l_joint1': 1.0})
        self.assertAlmostEqual(self.sent_positions()['arm_l_joint1'], 0.1)
        self.assertEqual((result['success'], result['status']), (False, 'aborted'))
        self.assertIn('step', result['message'])
        self.assertAlmostEqual(result['final']['arm_l_joint1'], 0.1)

    def test_a_clipped_move_keeps_the_direction_of_the_joint_vector(self):
        self.client.move_joints({'arm_l_joint1': 1.0, 'arm_l_joint2': 0.05})
        positions = self.sent_positions()
        self.assertAlmostEqual(positions['arm_l_joint1'], 0.1)
        self.assertAlmostEqual(positions['arm_l_joint2'], 0.005)

    def test_the_lift_step_limit_is_in_metres(self):
        self.client.move_joints({'lift_joint': -0.3})
        self.assertAlmostEqual(self.sent_positions()['lift_joint'], -0.02)

    def test_a_small_move_is_sent_whole_and_succeeds(self):
        result = self.client.move_joints({'arm_l_joint1': 0.08})
        self.assertEqual((result['success'], result['status']), (True, 'succeeded'), result)
        self.assertAlmostEqual(self.sent_positions()['arm_l_joint1'], 0.08)

    def test_the_step_is_counted_from_the_measured_position_each_time(self):
        self.client.move_joints({'arm_l_joint1': 1.0})
        self.client.move_joints({'arm_l_joint1': 1.0})
        self.assertAlmostEqual(self.sent_positions()['arm_l_joint1'], 0.2)

    def test_the_duration_follows_the_speed_limit_and_speed_scale(self):
        self.client.move_joints({'arm_l_joint1': 0.09})
        self.assertGreaterEqual(self.link.sent[-1].points[-1].time_s, 0.09 / 0.3 - 1e-9)
        self.client.move_joints({'arm_l_joint1': 0.0}, 0.5)  # back by 0.09 at half speed
        self.assertGreaterEqual(self.link.sent[-1].points[-1].time_s, 0.09 / 0.15 - 1e-9)

    def test_a_trajectory_names_only_the_commanded_joints_of_one_controller(self):
        self.client.move_joints({'arm_r_joint3': 0.05})
        goal = self.link.sent[-1]
        self.assertEqual((goal.controller, goal.joints), ('arm_r_controller', ['arm_r_joint3']))


class SlowRobot(Armed):
    config = {'max_speed_rad_s': 0.05}

    def test_the_speed_limit_is_configurable(self):
        self.client.move_joints({'arm_l_joint1': 0.1})
        self.assertAlmostEqual(self.link.sent[-1].points[-1].time_s, 2.0, places=6)
        self.assertEqual(self.api.safety()['max_speed_rad_s'], 0.05)


class WideStep(Armed):
    config = {'step_rad': 3.0}

    def test_the_step_limit_is_configurable(self):
        result = self.client.move_joints({'arm_l_joint1': 1.0})
        self.assertTrue(result['success'], result)
        self.assertEqual(self.api.safety()['step_limit_rad'], 3.0)

    def test_a_limit_of_the_profile_is_enforced_with_nothing_sent(self):
        # SG2 arm_l_joint7 goes up to 1.8201, arm_r_joint2 only up to 0 (the BG2 file says otherwise for the first)
        for name, value in (('arm_l_joint7', 1.9), ('arm_l_joint7', -1.6), ('arm_r_joint2', 0.05)):
            result = self.client.move_joints({name: value})
            self.assertEqual((result['success'], result['status'], result['code']), (False, 'rejected', 'unreachable'),
                             (name, result))
        self.assertEqual(self.link.sent, [])

    def test_a_target_inside_the_sg2_limits_is_sent(self):
        self.assertTrue(self.client.move_joints({'arm_l_joint7': 1.8})['success'])
        self.assertTrue(self.client.move_joints({'arm_r_joint2': -0.5})['success'])


class BadInput(Armed):
    def test_unknown_joints_and_the_finger_joint_are_refused(self):
        for name in ('arm_x_joint1', 'gripper_l_joint1', 'left_wheel_steer'):
            result = self.client.move_joints({name: 0.0})
            self.assertEqual((result['success'], result['status'], result['code']), (False, 'rejected', 'software'), name)
        self.assertEqual(self.link.sent, [])

    def test_nan_and_text_targets_are_refused(self):
        for value in ('NaN', '"0.1"', 'null'):
            body = '{"capability":"joints","command":"move","params":{"targets":{"arm_l_joint1":%s}}}' % value
            request = urllib.request.Request(self.url + '/command', data=body.encode(),
                                             headers={'Content-Type': 'application/json'})
            with urllib.request.urlopen(request, timeout=10) as reply:
                self.assertEqual(json.loads(reply.read())['status'], 'rejected', value)
        self.assertEqual(self.link.sent, [])

    def test_a_speed_scale_outside_0_1_is_refused(self):
        for scale in (0.0, 1.5, -1.0):
            result = self.client.move_joints({'arm_l_joint1': 0.01}, scale)
            self.assertEqual((result['success'], result['status']), (False, 'rejected'), scale)
        self.assertEqual(self.link.sent, [])

    def test_an_unknown_command_is_unsupported(self):
        result = MotionClient().command('base', 'navigate', {})
        self.assertEqual((result['ok'], result['status']), (False, 'unsupported'))
        self.assertEqual(self.link.sent, [])


class StaleAndLostLink(Armed):
    def test_a_stale_joint_state_disarms_and_cancels(self):
        self.link.freeze()
        self.link.advance(2.0)
        self.api.check_watchdog()
        status = self.api.safety()
        self.assertEqual((status['armed'], status['stale']), (False, True))
        self.assertGreaterEqual(len(self.link.cancel_calls), 1)

    def test_a_fresh_state_does_not_disarm(self):
        self.link.advance(0.5)
        self.api.check_watchdog()
        self.assertTrue(self.api.safety()['armed'])

    def test_after_a_stale_disarm_moves_and_arming_are_refused_until_the_state_is_back(self):
        self.link.freeze()
        self.link.advance(2.0)
        self.api.check_watchdog()
        self.assertFalse(self.client.move_joints({'lift_joint': -0.01})['success'])
        self.assertFalse(self.api.arm()['success'])
        self.link.unfreeze()
        self.assertTrue(self.api.arm()['success'])  # no latch: the operator arms again on purpose

    def test_the_state_is_not_served_while_stale(self):
        self.link.freeze()
        self.link.advance(2.0)
        with self.assertRaises(MotionError) as caught:
            self.client.state()
        self.assertEqual(caught.exception.status, 503)

    def test_a_lost_link_disarms_and_says_down(self):
        self.link.up = False
        self.api.check_watchdog()
        status = self.api.safety()
        self.assertEqual((status['armed'], status['link']), (False, 'down'))

    def test_a_move_in_flight_is_cancelled_when_the_state_goes_stale(self):
        self.link.mode = 'hold'
        thread, outcome = self.run_in_thread(self.client.move_joints, {'arm_l_joint1': 0.05})
        self.link.wait_for_goal()
        self.link.freeze()
        self.link.advance(2.0)
        thread.join(10)
        result = outcome['value']
        self.assertFalse(result['success'], result)
        self.assertFalse(self.api.safety()['armed'])
        self.assertGreaterEqual(len(self.link.cancel_calls), 1)

    def test_a_non_finite_reading_counts_as_stale(self):
        self.link.positions['arm_l_joint1'] = float('nan')
        self.api.check_watchdog()
        self.assertEqual((self.api.safety()['armed'], self.api.safety()['stale']), (False, True))


class StopAndDisarmCancel(Armed):
    def start_move(self):
        self.link.mode = 'hold'  # the goal stays open until it is cancelled
        thread, outcome = self.run_in_thread(self.client.move_joints, {'arm_l_joint1': 0.05})
        self.link.wait_for_goal()
        return thread, outcome

    def test_stop_cancels_the_running_goal_and_the_move_reports_canceled(self):
        thread, outcome = self.start_move()
        status, body = http(self.url, '/stop', {})
        thread.join(10)
        self.assertEqual((status, body['success']), (200, True))
        self.assertEqual((outcome['value']['success'], outcome['value']['status']), (False, 'canceled'))
        self.assertGreaterEqual(len(self.link.cancel_calls), 1)

    def test_stop_works_when_nothing_runs_and_while_disarmed(self):
        self.api.disarm()
        self.assertTrue(http(self.url, '/stop', {})[1]['success'])

    def test_the_cancel_route_of_the_skills_stops_too(self):
        thread, outcome = self.start_move()
        self.assertTrue(self.client.cancel()['ok'])
        thread.join(10)
        self.assertEqual(outcome['value']['status'], 'canceled')

    def test_disarm_cancels_the_running_goal(self):
        thread, outcome = self.start_move()
        self.api.disarm()
        thread.join(10)
        self.assertFalse(outcome['value']['success'])
        self.assertFalse(self.api.safety()['armed'])

    def test_a_second_move_on_the_same_controller_is_busy(self):
        thread, outcome = self.start_move()
        result = self.client.move_joints({'arm_l_joint2': 0.01})
        self.assertEqual((result['success'], result['status']), (False, 'busy'))
        self.api.stop()
        thread.join(10)

    def test_another_controller_may_move_meanwhile(self):
        thread, outcome = self.start_move()
        self.link.mode = 'instant'
        self.assertTrue(self.client.move_joints({'lift_joint': -0.01})['success'])
        self.api.stop()
        thread.join(10)

    def test_a_move_that_never_ends_times_out_and_is_cancelled(self):
        thread, outcome = self.start_move()
        self.link.advance(1000.0)
        thread.join(10)
        self.assertEqual(outcome['value']['status'], 'timeout')
        self.assertGreaterEqual(len(self.link.cancel_calls), 1)

    def test_a_goal_the_controller_refuses_is_a_failed_move(self):
        self.link.mode = 'reject'
        result = self.client.move_joints({'arm_l_joint1': 0.05})
        self.assertEqual((result['success'], result['status']), (False, 'aborted'))

    def test_a_link_that_cannot_send_is_a_failed_move_not_a_crash(self):
        self.link.refuse = True
        result = self.client.move_joints({'arm_l_joint1': 0.05})
        self.assertEqual((result['success'], result['status']), (False, 'aborted'))
        self.assertEqual(result['code'], 'hw_fault')


class Estop(RealServiceTest):
    def setUp(self):
        self.latch_dir = Path(tempfile.mkdtemp(prefix='latch_'))
        super().setUp()

    def test_estop_disarms_cancels_and_refuses_moves_and_arming(self):
        self.api.arm()
        self.assertTrue(MotionClient().estop()['ok'])
        status = self.api.safety()
        self.assertEqual((status['armed'], status['estopped']), (False, True))
        result = MotionClient().move_joints({'lift_joint': -0.01})
        self.assertEqual((result['success'], result['status']), (False, 'estopped'))
        self.assertFalse(self.api.arm()['success'])
        self.assertEqual(self.link.sent, [])

    def test_the_estop_is_never_cleared_by_arming_a_stale_state_or_a_new_link(self):
        MotionClient().estop()
        self.api.arm()
        self.link.freeze()
        self.link.unfreeze()
        self.assertTrue(self.api.safety()['estopped'])

    def test_clearing_does_not_arm(self):
        MotionClient().estop()
        self.assertTrue(MotionClient().estop_clear()['ok'])
        status = self.api.safety()
        self.assertEqual((status['estopped'], status['armed']), (False, False))
        self.assertTrue(self.api.arm()['success'])

    def test_the_latch_survives_a_restart(self):
        MotionClient().estop()
        self.service.close()
        self.api.close()
        self.build()
        self.assertTrue(self.api.safety()['estopped'])
        self.assertFalse(self.api.arm()['success'])
        MotionClient().estop_clear()
        self.service.close()
        self.api.close()
        self.build()
        self.assertFalse(self.api.safety()['estopped'])


class NeverARealRobot(RealServiceTest):
    def test_importing_the_package_does_not_load_ros(self):
        import sys
        import aiworker_robot.real  # noqa: F401, PLC0415
        import aiworker_robot.real.link  # noqa: F401, PLC0415
        self.assertNotIn('rclpy', sys.modules)

    def test_the_ros_link_needs_rclpy_and_says_so_without_it(self):
        from aiworker_robot.real.ros2_link import Ros2Link  # noqa: PLC0415
        try:
            import rclpy  # noqa: F401, PLC0415
        except ImportError:
            with self.assertRaises(LinkError) as caught:
                Ros2Link(self.profile.controllers).open()
            self.assertIn('rclpy', str(caught.exception))
        else:
            self.skipTest('rclpy is installed: opening the link would reach a robot network')

    def test_the_api_needs_a_link_it_is_given(self):
        from aiworker_robot.real.api import RealApi  # noqa: PLC0415
        from aiworker_robot.real.safety import SafetyConfig  # noqa: PLC0415
        with self.assertRaises(TypeError):
            RealApi(self.profile, config=SafetyConfig())  # no default link: nothing connects by itself

    def test_a_fake_link_never_opens_a_socket(self):
        import socket  # noqa: PLC0415
        link = FakeLink(self.profile.joint_names())
        opened = []
        real_connect = socket.socket.connect
        socket.socket.connect = lambda self, address: opened.append(address)  # noqa: ARG005
        try:
            link.open()
            link.send_trajectory('lift_controller', ['lift_joint'], [TrajectoryPoint({'lift_joint': -0.01}, 1.0)])
        finally:
            socket.socket.connect = real_connect
        self.assertEqual(opened, [])
