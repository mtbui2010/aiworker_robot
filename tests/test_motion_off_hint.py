"""A scene server without MOTION=1 has no motion routes: the skill's message says what to do."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from aiworker_robot.skills._motion_client import MotionClient, MotionError


class NoMotion(BaseHTTPRequestHandler):
    """What the scene server answers on the motion paths when motion is off."""

    def do_GET(self):
        body = b'{"error": "not found"}'
        self.send_response(404)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class MotionOffHint(unittest.TestCase):
    def test_a_404_names_the_switch(self):
        server = ThreadingHTTPServer(('127.0.0.1', 0), NoMotion)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with self.assertRaises(MotionError) as raised:
            MotionClient('http://127.0.0.1:%d' % server.server_address[1]).joint_state()
        self.assertIn('MOTION=1', str(raised.exception))


if __name__ == '__main__':
    unittest.main()
