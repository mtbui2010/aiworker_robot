"""Job SL1, pure part 2: the drive plan of the mapping run and its client. No ROS, no MuJoCo, no real service (a fake HTTP server)."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import json
import math
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from aiworker_robot import slam_drive, slam_map
from aiworker_robot.real.base import BaseConfig

ROOT = Path(__file__).resolve().parents[1]
ROOM = ROOT / 'sim' / 'scenes' / 'sg2' / 'mapping_room.xml'
CAPS = BaseConfig()  # the base service's own caps
MIN_CLEARANCE_M = 0.55  # the loop stays this far from every solid: the lidar stop is at 0.4 m and the robot is about 0.35 m wide each side


class Plan(unittest.TestCase):
    def setUp(self):
        self.plan = slam_drive.plan_path(slam_drive.LOOP)

    def test_every_move_is_inside_the_base_caps_and_the_move_limit(self):
        for move in self.plan:
            self.assertLessEqual(math.hypot(move.vx, move.vy), CAPS.max_linear_m_s * (1 + 1e-9))
            self.assertLessEqual(abs(move.wz), CAPS.max_angular_rad_s * (1 + 1e-9))
            self.assertGreater(move.duration_s, 0.0)
            self.assertLessEqual(move.duration_s, slam_drive.MAX_MOVE_S)
            self.assertLess(slam_drive.MAX_MOVE_S, CAPS.max_duration_s)  # the service would cut a longer one and say so

    def test_a_move_is_a_straight_line_or_a_turn_never_both(self):
        for move in self.plan:
            self.assertTrue((move.wz == 0.0) != (move.vx == 0.0 and move.vy == 0.0))

    def test_the_loop_closes_at_the_start_facing_the_way_it_started(self):
        x, y, yaw = slam_drive.poses_of(self.plan, dt=0.5)[-1]
        self.assertAlmostEqual(x, 0.0, delta=0.01)
        self.assertAlmostEqual(y, 0.0, delta=0.01)
        self.assertAlmostEqual(math.remainder(yaw, 2 * math.pi), 0.0, delta=0.01)

    def test_the_loop_covers_the_room_it_is_built_for(self):
        xs, ys = zip(*slam_drive.viewpoints_of(self.plan, dt=0.5))
        self.assertAlmostEqual(max(xs), 2.6, delta=0.01)
        self.assertAlmostEqual(max(ys), 1.1, delta=0.01)
        self.assertAlmostEqual(min(ys), -1.1, delta=0.01)

    def test_the_loop_keeps_clear_of_every_wall_and_block(self):
        boxes = slam_map.scene_boxes(ROOM)
        worst = min(slam_map.nearest_surface(boxes, x, y) for x, y in slam_drive.viewpoints_of(self.plan, dt=0.25))
        self.assertGreaterEqual(worst, MIN_CLEARANCE_M, 'the loop passes %.2f m from a solid' % worst)

    def test_the_loop_never_goes_through_a_solid(self):
        boxes = slam_map.scene_boxes(ROOM)
        for x, y in slam_drive.viewpoints_of(self.plan, dt=0.25):
            self.assertFalse(any(abs(x - box.cx) < box.hx and abs(y - box.cy) < box.hy for box in boxes), (x, y))

    def test_the_run_is_a_few_minutes_not_an_hour(self):
        seconds = slam_drive.total_seconds(self.plan)
        self.assertGreater(seconds, 60)
        self.assertLess(seconds, 300)

    def test_a_turn_of_ninety_degrees_takes_ninety_degrees(self):
        turn = slam_drive.plan_path([('turn', 90)])
        self.assertAlmostEqual(sum(m.wz * m.duration_s for m in turn), math.pi / 2, places=9)
        backwards = slam_drive.plan_path([('forward', -0.3)])
        self.assertAlmostEqual(sum(m.vx * m.duration_s for m in backwards), -0.3, places=9)

    def test_a_speed_above_the_caps_is_refused_not_clipped_silently(self):
        with self.assertRaises(ValueError):
            slam_drive.plan_path([('forward', 1.0)], linear=0.5)
        with self.assertRaises(ValueError):
            slam_drive.plan_path([('turn', 90)], angular=1.0)

    def test_an_unknown_leg_is_refused(self):
        with self.assertRaises(ValueError):
            slam_drive.plan_path([('strafe', 1.0)])

    def test_a_loop_that_ends_off_the_start_is_noticed(self):
        open_loop = slam_drive.plan_path(slam_drive.LOOP[:-3])
        x, y, _ = slam_drive.poses_of(open_loop, dt=0.5)[-1]
        self.assertGreater(math.hypot(x, y), 1.0)


class FakeService(BaseHTTPRequestHandler):
    """A stand-in for the sim's motion service: records every POST, answers moves with `fail_at`'s status."""

    log = []
    fail_at = None

    def do_POST(self):  # noqa: N802  (the name http.server calls)
        body = self.rfile.read(int(self.headers.get('Content-Length', 0)))
        FakeService.log.append((self.path, json.loads(body or b'{}'), self.headers.get_content_type()))
        moves = sum(1 for path, _, _ in FakeService.log if path == '/base/move')
        if self.path == '/base/move':
            ok = FakeService.fail_at != moves
            answer = {'ok': ok, 'status': 'success' if ok else 'aborted', 'msg': '' if ok else 'lidar stop: something at 0.31 m',
                      'final': {'x': 0.1 * moves, 'y': 0.0, 'yaw': 0.0}}
        else:
            answer = {'success': True, 'message': 'ok'}
        data = json.dumps(answer).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):  # the test output stays clean
        pass


class RunPlan(unittest.TestCase):
    def setUp(self):
        FakeService.log, FakeService.fail_at = [], None
        self.server = HTTPServer(('127.0.0.1', 0), FakeService)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url = 'http://127.0.0.1:%d' % self.server.server_address[1]
        self.plan = slam_drive.plan_path([('forward', 0.5), ('turn', 90)])

    def paths(self):
        return [path for path, _, _ in FakeService.log]

    def test_it_arms_sends_every_move_in_order_then_stops_and_disarms(self):
        answers = slam_drive.run_plan(self.url, self.plan, log=lambda text: None)
        self.assertEqual(len(answers), len(self.plan))
        self.assertEqual(self.paths(), ['/arm'] + ['/base/move'] * len(self.plan) + ['/base/stop', '/disarm'])
        sent = [body for path, body, _ in FakeService.log if path == '/base/move']
        self.assertEqual(sent, [move.body() for move in self.plan])
        self.assertTrue(all(kind == 'application/json' for _, _, kind in FakeService.log))

    def test_it_stops_at_the_first_move_that_fails_and_still_disarms(self):
        FakeService.fail_at = 2
        with self.assertRaises(slam_drive.DriveError) as caught:
            slam_drive.run_plan(self.url, self.plan, log=lambda text: None)
        self.assertIn('lidar stop', str(caught.exception))
        self.assertEqual(self.paths(), ['/arm', '/base/move', '/base/move', '/base/stop', '/disarm'])

    def test_a_refused_arm_sends_no_move(self):
        def refuse(url, path, body=None, timeout=0):
            return {'success': False, 'message': 'estop latched'} if path == '/arm' else {'success': True}
        with self.assertRaises(slam_drive.DriveError):
            slam_drive.run_plan(self.url, self.plan, log=lambda text: None, post=refuse)

    def test_the_real_robots_ports_and_other_hosts_are_refused_before_any_byte(self):
        for url in ('http://127.0.0.1:22020', 'http://localhost:21020', 'http://192.168.6.2:22020', 'http://192.168.6.2:9039'):
            with self.assertRaises(slam_drive.DriveError, msg=url):
                slam_drive.run_plan(url, self.plan, log=lambda text: None)
        self.assertEqual(FakeService.log, [])


if __name__ == '__main__':
    unittest.main()
