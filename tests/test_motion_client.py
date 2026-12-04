"""MotionClient: the unified robot service over HTTP; a failed command is a result, anything else a MotionError."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import socket
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from fake_motion_server import FakeMotionTest

from aiworker_robot.skills._motion_client import MotionClient, MotionError


class Routes(FakeMotionTest):
    def test_joint_state_returns_the_positions_by_name(self):
        self.robot.joints['lift_joint'] = -0.25
        self.assertEqual(MotionClient().joint_state()['lift_joint'], -0.25)

    def test_tool_pose_asks_for_the_arm(self):
        pose = MotionClient().tool_pose('right')
        self.assertEqual(pose['position'], [0.3, -0.2, 0.9])
        self.assertEqual(pose['quaternion'], [0.0, 0.0, 0.0, 1.0])

    def test_move_joints_posts_targets_and_speed_scale_and_returns_the_result(self):
        result = MotionClient().move_joints({'lift_joint': -0.1}, 0.5)
        self.assertEqual(self.robot.posts('/move_joints'), [{'targets': {'lift_joint': -0.1}, 'speed_scale': 0.5}])
        self.assertEqual((result['success'], result['final']), (True, {'lift_joint': -0.1}))

    def test_move_cartesian_posts_the_pose(self):
        result = MotionClient().move_cartesian('left', (0.4, 0.1, 1.0), (0.0, 0.0, 0.0, 1.0), 1.0)
        self.assertTrue(result['success'])
        self.assertEqual(self.robot.posts('/move_cartesian'), [
            {'arm': 'left', 'position': [0.4, 0.1, 1.0], 'quaternion': [0.0, 0.0, 0.0, 1.0], 'speed_scale': 1.0}])

    def test_a_failed_move_is_a_result_not_an_error(self):
        self.robot.fail_with = ('unreachable', 'no joint solution')
        result = MotionClient().move_cartesian('left', [9, 9, 9], [0, 0, 0, 1], 1.0)
        self.assertEqual((result['success'], result['status'], result['code'], result['message']),
                         (False, 'rejected', 'unreachable', 'no joint solution'))

    def test_a_gripper_is_commanded_by_its_width(self):
        result = MotionClient().move_gripper('left', 0.0538, 0.5)
        self.assertTrue(result['success'])
        self.assertAlmostEqual(result['final']['left'], 0.0538)
        self.assertAlmostEqual(self.robot.joints['gripper_l_joint1'], 0.55)


class Errors(FakeMotionTest):
    def test_a_refused_command_carries_the_servers_message_and_code(self):
        result = MotionClient().move_joints({'nope': 0.0}, 1.0)
        self.assertEqual((result['success'], result['status'], result['code']), (False, 'rejected', 'software'))
        self.assertRegex(result['message'], 'unknown joint.*nope')

    def test_a_non_finite_target_is_never_sent(self):
        with self.assertRaises(MotionError):
            MotionClient().move_joints({'lift_joint': float('nan')}, 1.0)
        self.assertEqual(self.robot.requests, [])

    def test_a_server_that_is_down(self):
        with self.assertRaisesRegex(MotionError, 'not reachable'):
            MotionClient('http://127.0.0.1:1').joint_state()

    def test_the_url_comes_from_the_scene_url(self):
        self.assertEqual(MotionClient().url, self.url)


class StrangeServers(unittest.TestCase):
    """Replies a door must never send still end as MotionError."""

    def serve(self, status, body):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(status)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                self.rfile.read(int(self.headers.get('Content-Length') or 0))
                self.do_GET()

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return MotionClient('http://127.0.0.1:%d' % server.server_address[1])

    def test_a_door_without_motion_routes_says_so(self):
        client = self.serve(404, b'{"error": "not found"}')
        with self.assertRaisesRegex(MotionError, '404.*not found'):
            client.joint_state()

    def test_a_reply_that_is_not_json(self):
        with self.assertRaises(MotionError):
            self.serve(200, b'<html>').joint_state()

    def test_a_reply_without_the_expected_fields(self):
        client = self.serve(200, b'{"ok": true}')
        for call in (client.joint_state, lambda: client.tool_pose('left'),
                     lambda: client.move_joints({}, 1.0)):
            with self.assertRaisesRegex(MotionError, 'unexpected reply'):
                call()

    def test_no_answer_in_time_cancels_and_says_to_check_the_robot(self):
        silent = socket.socket()
        silent.bind(('127.0.0.1', 0))
        silent.listen(1)  # accepts the connection, never answers
        self.addCleanup(silent.close)
        client = MotionClient('http://127.0.0.1:%d' % silent.getsockname()[1], move_timeout_s=0.3)
        client.read_timeout_s = 0.3  # the cancel it sends gets no answer either
        with self.assertRaisesRegex(MotionError, 'cancel was sent.*stands still'):
            client.move_joints({'lift_joint': 0.0}, 1.0)


if __name__ == '__main__':
    unittest.main()
