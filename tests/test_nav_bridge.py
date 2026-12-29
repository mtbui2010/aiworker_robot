"""Job NV1, pure part 1: the bridge from Nav2's velocity to the base service's short moves (one writer of the base's motion).

No ROS, no MuJoCo, no HTTP: a fake service answers the bridge's two calls (`safety` and `move`) the way the real one does
(Result bodies, aiworker_robot/real/base_drive.py), and a fake clock stands in for time.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import math
import unittest

from aiworker_robot.nav import cmd_bridge
from aiworker_robot.real.base import BaseConfig

CAPS = BaseConfig()  # the service's own default caps: 0.1 m/s, 0.2 rad/s, watchdog 0.3 s


def answer(status='succeeded', code='', msg=''):
    """A POST /base/move body, with the keys of robot_body's Result."""
    return {'ok': status == 'succeeded', 'status': status, 'code': code, 'msg': msg, 'final': {}, 'data': {}}


class FakeService:
    """The service as the bridge sees it: `moves` records every body, `replies` is what the next moves answer, `safety` what it reports."""

    def __init__(self):
        self.moves, self.replies, self.stops, self.armed, self.estopped, self.fail = [], [], 0, True, False, None
        self.stop_during_move = False  # a Stop lands while a move runs: the move answers `canceled` and the counter goes up

    def safety(self):
        if self.fail:
            raise cmd_bridge.ServiceError(self.fail)
        return {'armed': self.armed, 'estopped': self.estopped, 'stops': self.stops}

    def move(self, body):
        self.moves.append(body)
        self.stops += self.stop_during_move
        if self.fail:
            raise cmd_bridge.ServiceError(self.fail)
        return self.replies.pop(0) if self.replies else answer()


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


class Bridge(unittest.TestCase):
    def setUp(self):
        self.service, self.clock, self.halts = FakeService(), Clock(), []
        self.bridge = cmd_bridge.MoveBridge(self.service, CAPS, clock=self.clock, on_halt=self.halts.append)

    def drive(self, vx=0.05, vy=0.0, wz=0.0):
        self.bridge.on_twist(vx, vy, wz)
        return self.bridge.step()


class Clipping(unittest.TestCase):
    def test_a_velocity_inside_the_caps_goes_through_unchanged(self):
        move, notes = cmd_bridge.to_move(CAPS, 0.05, -0.03, 0.1, 0.25)
        self.assertEqual((move['vx'], move['vy'], move['wz'], move['duration_s']), (0.05, -0.03, 0.1, 0.25))
        self.assertEqual(notes, ())

    def test_a_linear_speed_above_the_cap_is_cut_with_its_direction_kept_and_said(self):
        move, notes = cmd_bridge.to_move(CAPS, 0.3, 0.4, 0.0, 0.25)  # 0.5 m/s asked, 0.1 allowed
        self.assertAlmostEqual(math.hypot(move['vx'], move['vy']), CAPS.max_linear_m_s)
        self.assertAlmostEqual(move['vy'] / move['vx'], 4 / 3)
        self.assertEqual(len(notes), 1)
        self.assertIn('cut to the cap', notes[0])

    def test_a_turn_above_the_cap_is_cut_and_keeps_its_sign(self):
        move, notes = cmd_bridge.to_move(CAPS, 0.0, 0.0, -0.8, 0.25)
        self.assertEqual(move['wz'], -CAPS.max_angular_rad_s)
        self.assertEqual(len(notes), 1)

    def test_the_cut_move_is_one_the_service_does_not_call_clipped(self):
        move, _ = cmd_bridge.to_move(CAPS, 0.3, 0.4, 0.9, 0.25)
        self.assertEqual(cmd_bridge.clip_velocity(CAPS, move['vx'], move['vy'], move['wz']).notes, ())  # the service would answer `aborted`

    def test_a_step_is_inside_the_watchdog_and_the_move_limit(self):
        move, _ = cmd_bridge.to_move(CAPS, 0.05, 0.0, 0.0, 9.0)
        self.assertLessEqual(move['duration_s'], CAPS.watchdog_s)

    def test_a_zero_or_not_a_number_velocity_is_no_move(self):
        self.assertIsNone(cmd_bridge.to_move(CAPS, 0.0, 0.0, 0.0, 0.25))
        self.assertIsNone(cmd_bridge.to_move(CAPS, float('nan'), 0.0, 0.0, 0.25))
        self.assertIsNone(cmd_bridge.to_move(CAPS, float('inf'), 0.0, 0.0, 0.25))


class Moving(Bridge):
    def test_a_fresh_command_becomes_one_short_move(self):
        self.assertEqual(self.drive(0.08, 0.0, 0.1), 'moved')
        self.assertEqual(len(self.service.moves), 1)
        self.assertEqual(self.service.moves[0], {'vx': 0.08, 'vy': 0.0, 'wz': 0.1, 'duration_s': self.bridge.step_s})
        self.assertLessEqual(self.bridge.step_s, CAPS.watchdog_s)

    def test_the_latest_command_is_the_one_sent(self):
        self.bridge.on_twist(0.01, 0.0, 0.0)
        self.bridge.on_twist(0.06, 0.0, 0.0)
        self.bridge.step()
        self.assertEqual(self.service.moves[0]['vx'], 0.06)

    def test_a_clipped_command_is_counted_and_reported_never_hidden(self):
        self.drive(0.3, 0.4, 0.0)
        self.assertAlmostEqual(math.hypot(self.service.moves[0]['vx'], self.service.moves[0]['vy']), CAPS.max_linear_m_s)
        summary = self.bridge.summary()
        self.assertEqual(summary['clipped'], 1)
        self.assertAlmostEqual(summary['largest_asked_linear'], 0.5)
        self.assertIn('cut to the cap', summary['last_clip'])

    def test_nothing_asked_nothing_sent(self):
        self.assertEqual(self.bridge.step(), 'idle')  # no command ever
        self.assertEqual(self.service.moves, [])

    def test_zero_velocity_from_nav2_is_idle_not_a_move(self):
        self.assertEqual(self.drive(0.0, 0.0, 0.0), 'idle')
        self.assertEqual(self.service.moves, [])


class Watchdog(Bridge):
    def test_when_nav2_goes_quiet_no_further_move_is_sent(self):
        self.drive()
        self.clock.t += self.bridge.command_timeout_s + 0.01
        self.assertEqual(self.bridge.step(), 'idle')
        self.assertEqual(len(self.service.moves), 1)

    def test_a_command_just_inside_the_timeout_still_drives(self):
        self.bridge.on_twist(0.05, 0.0, 0.0)
        self.clock.t += self.bridge.command_timeout_s - 0.01
        self.assertEqual(self.bridge.step(), 'moved')

    def test_the_timeout_is_not_longer_than_a_move_plus_the_services_watchdog(self):
        self.assertLessEqual(self.bridge.command_timeout_s, self.bridge.step_s + CAPS.watchdog_s)

    def test_the_bridge_drives_again_when_nav2_does(self):
        self.drive()
        self.clock.t += 5.0
        self.assertEqual(self.bridge.step(), 'idle')
        self.assertEqual(self.drive(), 'moved')


class Disarmed(Bridge):
    def test_a_disarmed_service_gets_no_move_and_the_bridge_halts(self):
        self.service.armed = False
        self.assertEqual(self.drive(), 'halted')
        self.assertEqual(self.service.moves, [])
        self.assertEqual(len(self.halts), 1)
        self.assertIn('disarmed', self.halts[0])

    def test_a_service_that_refuses_the_move_as_disarmed_halts_the_bridge(self):
        self.service.replies = [answer('rejected', 'software', 'disarmed (armed): arm the robot first')]
        self.assertEqual(self.drive(), 'halted')
        self.assertEqual(len(self.halts), 1)

    def test_the_bridge_never_arms_the_service(self):
        for name in ('arm', 'disarm', 'estop', 'clear_estop'):  # arming is the operator's: the bridge's service handle cannot do it
            self.assertFalse(hasattr(cmd_bridge.HttpService, name), name)


class Stopping(Bridge):
    def test_a_stop_of_the_service_between_two_moves_ends_the_motion(self):
        self.drive()
        self.service.stops += 1  # the operator pressed Stop in the gap between two moves
        self.assertEqual(self.drive(), 'halted')
        self.assertEqual(len(self.service.moves), 1)
        self.assertIn('stop', self.halts[0])

    def test_a_stop_while_nav2_was_quiet_does_not_end_the_next_goal(self):
        self.drive()
        self.clock.t += 5.0
        self.assertEqual(self.bridge.step(), 'idle')  # Nav2 finished its goal
        self.service.stops += 1  # later somebody pressed Stop (and disarmed) with nothing moving
        self.clock.t += 5.0
        self.assertEqual(self.drive(), 'moved')  # a Stop that ended nothing is not a reason to refuse the next goal
        self.assertEqual(self.halts, [])

    def test_a_move_the_service_cancelled_halts_the_bridge(self):
        self.service.replies = [answer('canceled', 'cancelled', 'cancelled (stopped)')]
        self.assertEqual(self.drive(), 'halted')

    def test_the_estop_halts_even_without_a_move_in_flight(self):
        self.service.estopped, self.service.armed = True, False
        self.assertEqual(self.drive(), 'halted')
        self.assertIn('e-stop', self.halts[0])

    def test_an_estopped_answer_to_a_move_halts(self):
        self.service.replies = [answer('estopped', 'estop', 'the emergency stop is latched')]
        self.assertEqual(self.drive(), 'halted')

    def test_while_halted_nav2_keeps_commanding_and_nothing_is_sent(self):
        self.service.stops = 0
        self.drive()
        self.service.stops += 1
        for _ in range(5):
            self.clock.t += 0.05
            self.assertEqual(self.drive(), 'halted')
        self.assertEqual(len(self.service.moves), 1)
        self.assertEqual(len(self.halts), 1)  # told once, not five times

    def test_after_nav2_went_quiet_a_new_goal_may_drive_again_if_the_service_is_armed(self):
        self.drive()
        self.service.stops += 1
        self.assertEqual(self.drive(), 'halted')
        self.clock.t += self.bridge.rearm_gap_s + 0.1  # Nav2 stopped (its goal was cancelled), later a new goal
        self.assertEqual(self.drive(), 'moved')
        self.assertEqual(len(self.service.moves), 2)

    def test_a_stop_that_cancelled_a_move_does_not_halt_the_next_goal_again(self):
        self.drive()
        self.service.stop_during_move = True  # Stop pressed while a move ran: the move answers `canceled`, the counter goes up too
        self.service.replies = [answer('canceled', 'cancelled', 'cancelled (stopped)')]
        self.assertEqual(self.drive(), 'halted')
        self.service.stop_during_move = False
        self.clock.t += self.bridge.rearm_gap_s + 0.1  # Nav2 was cancelled, later a new goal
        self.assertEqual(self.drive(), 'moved')  # the old Stop is spent: it must not end the new goal
        self.assertEqual(len(self.halts), 1)

    def test_after_the_pause_a_still_disarmed_service_still_gets_nothing(self):
        self.service.armed = False
        self.drive()
        self.clock.t += self.bridge.rearm_gap_s + 0.1
        self.assertEqual(self.drive(), 'halted')
        self.assertEqual(self.service.moves, [])


class Blocked(Bridge):
    def test_the_lidar_stop_is_counted_and_the_bridge_keeps_asking(self):
        self.service.replies = [answer('aborted', 'blocked', 'lidar stop: something at 0.31 m (bearing +5 deg) is closer than 0.40 m')]
        self.assertEqual(self.drive(), 'blocked')
        self.assertEqual(self.bridge.summary()['lidar_stops'], 1)
        self.assertEqual(self.halts, [])  # Nav2 may still find a way: this is not a Stop
        self.assertEqual(self.drive(), 'moved')

    def test_a_collision_is_told_apart_from_the_lidar_stop(self):
        self.service.replies = [answer('aborted', 'blocked', 'the base stopped by block_centre')]
        self.drive()
        summary = self.bridge.summary()
        self.assertEqual((summary['lidar_stops'], summary['collisions']), (0, 1))

    def test_a_base_that_is_busy_means_a_second_writer_and_halts(self):
        self.service.replies = [answer('busy', 'busy', 'the base is still moving')]
        self.assertEqual(self.drive(), 'halted')
        self.assertIn('another', self.halts[0])

    def test_an_unreachable_service_is_an_error_not_a_halt_and_sends_nothing_more(self):
        self.service.fail = 'connection refused'
        self.assertEqual(self.drive(), 'error')
        self.assertEqual(self.bridge.summary()['errors'], 1)
        self.service.fail = None
        self.assertEqual(self.drive(), 'moved')


class Summary(Bridge):
    def test_the_counts_add_up(self):
        self.drive()
        self.drive(0.3, 0.0, 0.0)
        self.service.replies = [answer('aborted', 'blocked', 'lidar stop: something at 0.3 m')]
        self.drive()
        summary = self.bridge.summary()
        self.assertEqual(summary['moves_sent'], 3)
        self.assertEqual(summary['moved'], 2)
        self.assertEqual(summary['lidar_stops'], 1)
        self.assertEqual(summary['clipped'], 1)


class RealRobotIsRefused(unittest.TestCase):
    def test_the_real_robots_service_ports_and_other_hosts_are_refused(self):
        for url in ('http://127.0.0.1:22020', 'http://localhost:21020', 'http://192.168.6.2:22020', 'http://10.0.0.5:9039'):
            with self.assertRaises(Exception, msg=url):
                cmd_bridge.HttpService(url)

    def test_a_loopback_sim_port_is_accepted(self):
        cmd_bridge.HttpService('http://127.0.0.1:9039')

    def test_the_real_robots_ros_domain_is_refused(self):
        with self.assertRaises(cmd_bridge.NotIsolated):
            cmd_bridge.check_environment({'ROS_DOMAIN_ID': '30', 'ROS_LOCALHOST_ONLY': '1'})
        with self.assertRaises(cmd_bridge.NotIsolated):
            cmd_bridge.check_environment({'ROS_DOMAIN_ID': '41'})  # not loopback only
        with self.assertRaises(cmd_bridge.NotIsolated):
            cmd_bridge.check_environment({'ROS_DOMAIN_ID': '41', 'ROS_LOCALHOST_ONLY': '1', 'RMW_IMPLEMENTATION': 'rmw_zenoh_cpp'})
        cmd_bridge.check_environment({'ROS_DOMAIN_ID': '41', 'ROS_LOCALHOST_ONLY': '1'})


if __name__ == '__main__':
    unittest.main()
