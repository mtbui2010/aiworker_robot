"""The base behind the real motion service, on a FakeLink with a base (a point model and a lidar): nothing here can reach a robot.

Needs Arm like the arms; speed caps clipped and REPORTED; a command is a velocity with a duration that the service renews, so
no command to the link outlives the 0.3 s watchdog; the lidar stops the base at 0.4 m in the direction of motion (the whole scan
for a turn); stop, disarm and the e-stop stop it; the e-stop latch refuses it.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import json
import math
import threading
import time
import urllib.error
import urllib.request

from real_fixture import RealServiceTest


def http(url, path, body=None, content_type='application/json'):
    """(status, decoded JSON) of one request; a POST sends `body` as JSON."""
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url + path, data=data, headers={'Content-Type': content_type})
    try:
        with urllib.request.urlopen(request, timeout=20) as reply:
            return reply.status, json.loads(reply.read())
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read())


class BaseTest(RealServiceTest):
    base = True

    def move(self, vx=0.0, vy=0.0, wz=0.0, duration_s=0.3, **extra):
        """POST /base/move; the Result body."""
        status, body = http(self.url, '/base/move', dict({'vx': vx, 'vy': vy, 'wz': wz, 'duration_s': duration_s}, **extra))
        self.assertEqual(status, 200, body)
        return body

    def arm(self):
        self.assertTrue(self.api.arm()['success'])

    def running_move(self, duration_s=3.0, vx=0.1):
        """Start a move in a thread and wait until the link has been given its first command."""
        thread, outcome = self.run_in_thread(lambda: self.move(vx=vx, duration_s=duration_s))
        deadline = time.monotonic() + 5
        while not self.link.base_commands and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertTrue(self.link.base_commands, 'the move never reached the link')
        return thread, outcome


class Refusals(BaseTest):
    def test_a_disarmed_service_refuses_the_base_and_sends_nothing(self):
        body = self.move(vx=0.05)
        self.assertEqual((body['ok'], body['status'], body['code']), (False, 'rejected', 'software'))
        self.assertIn('disarmed', body['msg'])
        self.assertEqual(self.link.base_commands, [])

    def test_the_estop_latch_refuses_the_base(self):
        self.arm()
        self.api.estop()
        body = self.move(vx=0.05)
        self.assertEqual((body['ok'], body['status'], body['code']), (False, 'estopped', 'estop'))
        self.assertEqual(self.link.base_commands, [])

    def test_clearing_the_estop_leaves_it_disarmed_so_still_refused(self):
        self.arm()
        self.api.estop()
        self.api.clear_estop()
        self.assertEqual(self.move(vx=0.05)['status'], 'rejected')

    def test_bad_requests_are_rejected_before_anything_moves(self):
        self.arm()
        for body in ({'vx': 'fast', 'duration_s': 1}, {'vx': True, 'duration_s': 1}, {'vx': math.nan, 'duration_s': 1},
                     {'vx': 0.05}, {'vx': 0.05, 'duration_s': 0}, {'vx': 0.05, 'duration_s': -1},
                     {'vx': 0.05, 'duration_s': math.inf}, {'duration_s': 1}, {'vx': 0, 'vy': 0, 'wz': 0, 'duration_s': 1},
                     {'vx': 0.05, 'duration_s': 1, 'speed': 2}):
            status, reply = http(self.url, '/base/move', body)
            self.assertEqual((status, reply['status'], reply['code']), (200, 'rejected', 'software'), body)
        self.assertEqual(self.link.base_commands, [])

    def test_a_link_without_a_base_answers_unsupported(self):
        self.link.base = False
        self.arm()
        body = self.move(vx=0.05)
        self.assertEqual((body['ok'], body['status']), (False, 'unsupported'))

    def test_the_move_route_needs_a_json_content_type(self):
        self.arm()
        status, body = http(self.url, '/base/move', {'vx': 0.05, 'duration_s': 0.3}, content_type='text/plain')
        self.assertEqual(status, 415)
        self.assertEqual(self.link.base_commands, [])


class Caps(BaseTest):
    def test_a_fast_translation_is_clipped_reported_and_run_at_the_cap(self):
        self.arm()
        body = self.move(vx=0.3, vy=0.4, duration_s=0.3)
        self.assertEqual((body['ok'], body['status'], body['code']), (False, 'aborted', 'software'))  # as an arm step clip
        self.assertTrue(body['data']['clipped'])
        self.assertIn('cut', body['msg'])
        self.assertAlmostEqual(math.hypot(body['data']['applied']['vx'], body['data']['applied']['vy']), 0.1)
        self.assertEqual({'vx': 0.3, 'vy': 0.4, 'wz': 0.0}, {k: v for k, v in body['data']['asked'].items() if k != 'duration_s'})
        for vx, vy, wz, _ in self.link.base_commands:
            self.assertLessEqual(math.hypot(vx, vy), 0.1 + 1e-9)
        self.assertGreater(len(self.link.base_commands), 0)

    def test_a_fast_turn_is_clipped_and_reported(self):
        self.arm()
        body = self.move(wz=-1.0, duration_s=0.3)
        self.assertEqual((body['status'], body['code']), ('aborted', 'software'))
        self.assertEqual(body['data']['applied']['wz'], -0.2)
        self.assertIn('turn rate', body['msg'])

    def test_a_long_duration_is_cut_to_the_cap_and_reported(self):
        plan = self.api.base.prepare({'vx': 0.05, 'duration_s': 60.0})  # prepared, not run: a minute is a long test
        self.assertEqual(plan.duration_s, 5.0)
        self.assertEqual(len(plan.notes), 1)
        self.assertIn('duration', plan.notes[0])

    def test_a_command_inside_every_cap_has_no_note(self):
        self.arm()
        body = self.move(vx=0.05, duration_s=0.3)
        self.assertEqual(body['status'], 'succeeded')
        self.assertFalse(body['data']['clipped'])

    def test_a_command_inside_the_caps_runs_and_is_measured(self):
        self.arm()
        body = self.move(vx=0.1, duration_s=0.5)
        self.assertEqual((body['ok'], body['status']), (True, 'succeeded'), body)
        self.assertAlmostEqual(body['data']['moved']['dx'], 0.05, delta=0.012)
        self.assertAlmostEqual(body['final']['x'], 0.05, delta=0.012)
        self.assertEqual(self.link.base_pose().vx, 0.0)  # it stopped at its end

    def test_the_move_is_judged_by_the_odometry_not_by_the_command(self):
        self.arm()
        body = self.move(wz=0.2, duration_s=1.0)
        self.assertAlmostEqual(body['data']['moved']['dyaw'], 0.2, delta=0.03)


class Watchdog(BaseTest):
    def test_no_command_to_the_link_outlives_the_watchdog_and_a_long_move_is_renewed(self):
        self.arm()
        body = self.move(vx=0.05, duration_s=1.0)
        self.assertEqual(body['status'], 'succeeded', body)
        self.assertGreater(len(self.link.base_commands), 5)  # renewed, not one long command
        for _, _, _, duration in self.link.base_commands:
            self.assertLessEqual(duration, 0.3 + 1e-9)

    def test_a_link_that_stops_taking_commands_ends_the_move_as_a_hardware_fault_and_the_base_does_not_go_on(self):
        self.arm()
        thread, outcome = self.run_in_thread(lambda: self.move(vx=0.1, duration_s=3.0))
        time.sleep(0.4)
        self.link.refuse = True  # the link fails from now on: no renewal reaches it
        thread.join(10)
        self.assertEqual(outcome['value']['status'], 'aborted')
        self.assertEqual(outcome['value']['code'], 'hw_fault')
        stopped_at = self.link.base_pose().x
        self.link.advance(5.0)
        self.assertAlmostEqual(self.link.base_pose().x, stopped_at, delta=0.001)
        self.assertLess(stopped_at, 0.1 * (0.4 + 0.3))  # never further than the watchdog period after the last renewal

    def test_a_stale_joint_state_disarms_and_stops_the_base_mid_move(self):
        self.arm()
        thread, outcome = self.running_move(duration_s=3.0)
        self.link.freeze()
        self.link.advance(5.0)  # the joint state is now older than stale_s: the watchdog of the service disarms
        thread.join(10)
        self.assertEqual(outcome['value']['status'], 'canceled', outcome)
        self.assertEqual(self.link.base_pose().vx, 0.0)
        self.assertFalse(self.api.safety()['armed'])


class Lidar(BaseTest):
    def test_a_wall_ahead_stops_the_forward_move_inside_0_4_m(self):
        self.link.add_wall(0.43, -0.5, 0.5)
        self.arm()
        body = self.move(vx=0.1, duration_s=2.0)
        self.assertEqual((body['ok'], body['status'], body['code']), (False, 'aborted', 'blocked'), body)
        self.assertLessEqual(body['data']['obstacle_m'], 0.4)  # rounded to the mm in the reply
        self.assertGreater(body['data']['obstacle_m'], 0.3)
        self.assertLess(body['final']['x'], 0.09)  # stopped soon after the wall came inside 0.4 m, not 0.2 m further
        self.assertGreater(body['final']['x'], 0.02)  # and it did move until then
        self.assertEqual(self.link.base_pose().vx, 0.0)

    def test_a_wall_already_closer_than_0_4_m_refuses_the_move_without_sending_it(self):
        self.link.add_wall(0.3, -0.5, 0.5)
        self.arm()
        body = self.move(vx=0.1, duration_s=1.0)
        self.assertEqual((body['status'], body['code']), ('aborted', 'blocked'))
        self.assertIn('0.30', body['msg'])
        self.assertEqual(self.link.base_commands, [])

    def test_the_direction_of_motion_decides_a_wall_behind_does_not_stop_a_forward_move(self):
        self.link.add_wall(-0.3, -0.5, 0.5)
        self.arm()
        self.assertEqual(self.move(vx=0.1, duration_s=0.3)['status'], 'succeeded')
        backwards = self.move(vx=-0.1, duration_s=0.3)
        self.assertEqual((backwards['status'], backwards['code']), ('aborted', 'blocked'))

    def test_sideways_motion_looks_to_the_side(self):
        self.link.obstacles.append((0.0, 0.3))  # 0.3 m to the left
        self.arm()
        self.assertEqual(self.move(vx=0.1, duration_s=0.3)['status'], 'succeeded')  # the nose is clear
        left = self.move(vy=0.1, duration_s=0.3)
        self.assertEqual((left['status'], left['code']), ('aborted', 'blocked'))
        self.assertEqual(self.move(vy=-0.1, duration_s=0.3)['status'], 'succeeded')  # away from it

    def test_a_turn_stops_for_anything_close_in_the_whole_scan(self):
        self.link.obstacles.append((-0.3, 0.1))  # behind the robot
        self.arm()
        body = self.move(wz=0.2, duration_s=0.5)
        self.assertEqual((body['status'], body['code']), ('aborted', 'blocked'), body)
        self.assertEqual(self.link.base_commands, [])

    def test_a_turn_in_the_clear_runs(self):
        self.link.add_wall(1.0, -0.5, 0.5)
        self.arm()
        self.assertEqual(self.move(wz=0.2, duration_s=0.5)['status'], 'succeeded')

    def test_an_object_that_appears_ahead_during_the_move_stops_it(self):
        self.arm()
        thread, outcome = self.running_move(duration_s=3.0)
        pose = self.link.base_pose()
        self.link.obstacles.append((pose.x + 0.35, pose.y))  # 0.35 m in front of the base now
        thread.join(10)
        self.assertEqual((outcome['value']['status'], outcome['value']['code']), ('aborted', 'blocked'))

    def test_no_fresh_scan_means_no_motion(self):
        self.link.freeze_scan()
        self.link.advance(3.0)
        self.arm()
        body = self.move(vx=0.05, duration_s=0.3)
        self.assertEqual((body['status'], body['code']), ('aborted', 'hw_fault'))
        self.assertIn('scan', body['msg'])
        self.assertEqual(self.link.base_commands, [])

    def test_the_link_collision_report_ends_the_move(self):
        self.arm()
        original = self.link.base_pose

        def pose():
            state = original()
            return state.__class__(state.x, state.y, state.yaw, state.vx, state.vy, state.wz, state.stamp, 'stopped by wall_ahead')

        self.link.base_pose = pose  # the sim link says the body ran into something
        body = self.move(vx=0.1, duration_s=1.0)
        self.assertEqual((body['status'], body['code']), ('aborted', 'blocked'))
        self.assertIn('wall_ahead', body['msg'])


class Stopping(BaseTest):
    def test_stop_stops_a_running_move(self):
        self.arm()
        thread, outcome = self.running_move()
        self.assertTrue(self.api.stop()['success'])
        thread.join(5)
        self.assertEqual(outcome['value']['status'], 'canceled', outcome)
        self.assertEqual(self.link.base_pose().vx, 0.0)

    def test_disarm_stops_a_running_move(self):
        self.arm()
        thread, outcome = self.running_move()
        self.api.disarm()
        thread.join(5)
        self.assertEqual(outcome['value']['status'], 'canceled', outcome)
        self.assertEqual(self.link.base_pose().vx, 0.0)
        self.assertEqual(self.move(vx=0.05)['status'], 'rejected')  # and the next one is refused

    def test_the_estop_stops_a_running_move_and_says_so(self):
        self.arm()
        thread, outcome = self.running_move()
        self.api.estop()
        thread.join(5)
        self.assertEqual(outcome['value']['status'], 'estopped', outcome)
        self.assertEqual(self.link.base_pose().vx, 0.0)

    def test_the_stop_and_cancel_routes_of_the_service_stop_the_base_too(self):
        self.arm()
        for path in ('/stop', '/cancel'):
            thread, outcome = self.running_move()
            status, _ = http(self.url, path, {})
            self.assertEqual(status, 200)
            thread.join(5)
            self.assertEqual(outcome['value']['status'], 'canceled', (path, outcome))
            self.link.base_commands.clear()

    def test_base_stop_works_armed_or_not_and_stops_a_move(self):
        status, body = http(self.url, '/base/stop', {})
        self.assertEqual((status, body['success']), (200, True))  # disarmed: still fine
        self.arm()
        thread, outcome = self.running_move()
        status, body = http(self.url, '/base/stop', {})
        self.assertTrue(body['success'])
        thread.join(5)
        self.assertEqual(outcome['value']['status'], 'canceled')
        self.assertEqual(self.link.base_pose().vx, 0.0)

    def test_a_stop_before_a_move_does_not_cancel_the_next_move(self):
        self.arm()
        self.api.stop()
        self.assertEqual(self.move(vx=0.05, duration_s=0.3)['status'], 'succeeded')

    def test_a_second_move_while_one_runs_is_busy(self):
        self.arm()
        thread, outcome = self.running_move()
        self.assertEqual(self.move(vx=0.05)['status'], 'busy')
        self.api.stop()
        thread.join(5)


class StateAndScan(BaseTest):
    def test_the_state_says_pose_velocity_limits_and_what_limited_the_last_move(self):
        self.arm()
        self.move(vx=0.3, duration_s=0.3)  # clipped
        status, state = http(self.url, '/base/state')
        self.assertEqual(status, 200)
        self.assertTrue(state['armed'])
        self.assertFalse(state['estopped'])
        self.assertEqual(set(state['pose']), {'x', 'y', 'yaw'})
        self.assertEqual(set(state['velocity']), {'vx', 'vy', 'wz'})
        self.assertFalse(state['moving'])
        self.assertEqual((state['limits']['max_linear_m_s'], state['limits']['max_angular_rad_s'], state['limits']['watchdog_s'],
                          state['limits']['stop_distance_m']), (0.1, 0.2, 0.3, 0.4))
        self.assertEqual(state['last_limit']['kind'], 'speed')
        self.assertIn('cut', state['last_limit']['detail'])
        self.assertIsNone(state['nearest_obstacle'])

    def test_the_state_reports_the_nearest_obstacle_and_an_obstacle_stop(self):
        self.link.add_wall(0.3, -0.5, 0.5)
        self.arm()
        self.move(vx=0.1, duration_s=0.5)
        state = http(self.url, '/base/state')[1]
        self.assertAlmostEqual(state['nearest_obstacle']['distance_m'], 0.3, delta=0.01)
        self.assertAlmostEqual(state['nearest_obstacle']['bearing_rad'], 0.0, delta=0.05)
        self.assertEqual(state['last_limit']['kind'], 'obstacle')

    def test_the_state_of_a_disarmed_service_is_readable(self):
        status, state = http(self.url, '/base/state')
        self.assertEqual((status, state['armed']), (200, False))

    def test_the_scan_route_gives_the_merged_scan(self):
        self.link.add_wall(0.8, -0.5, 0.5)
        status, scan = http(self.url, '/scan')
        self.assertEqual(status, 200)
        self.assertEqual(len(scan['ranges']), 960)
        self.assertEqual((scan['frame'], scan['range_min'], scan['range_max']), ('base_link', 0.05, 20.0))
        self.assertAlmostEqual(scan['ranges'][480], 0.8, delta=0.01)

    def test_a_link_without_a_base_has_no_scan_and_no_state(self):
        self.link.base = False
        self.assertEqual(http(self.url, '/scan')[0], 501)
        self.assertEqual(http(self.url, '/base/state')[0], 501)


class Concurrency(BaseTest):
    def test_reads_and_stops_from_other_threads_while_moving_do_not_break_it(self):
        self.arm()
        thread, outcome = self.running_move(duration_s=1.0)
        failures = []

        def read():
            try:
                for _ in range(20):
                    http(self.url, '/base/state')
                    http(self.url, '/scan')
            except Exception as err:  # noqa: BLE001
                failures.append(repr(err))

        readers = [threading.Thread(target=read) for _ in range(3)]
        for reader in readers:
            reader.start()
        for reader in readers:
            reader.join(30)
        thread.join(10)
        self.assertEqual(failures, [])
        self.assertEqual(outcome['value']['status'], 'succeeded')
