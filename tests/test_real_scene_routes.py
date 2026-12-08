"""On a real link (a FakeLink here) the scene routes of the sim answer 501 `unsupported`: the robot has no scene to read.

The same routes are served by the sim link (tests/test_real_sim_service.py). R5: what cannot be done is said, never
answered with an empty or invented body. These tests need no mujoco.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import json
import urllib.error
import urllib.request

from real_fixture import RealServiceTest

ROUTES = ('/scene', '/rgbd?camera=head_cam', '/snapshot.png?camera=head_cam', '/camera/head_cam.png')


class RealLinkHasNoScene(RealServiceTest):
    def get(self, path):
        try:
            with urllib.request.urlopen(self.url + path, timeout=10) as reply:
                return reply.status, reply.read()
        except urllib.error.HTTPError as err:
            return err.code, err.read()

    def test_every_scene_route_says_unsupported(self):
        for path in ROUTES:
            with self.subTest(path=path):
                status, body = self.get(path)
                self.assertEqual(status, 501)
                self.assertIn('unsupported', json.loads(body)['error'])

    def test_the_link_has_no_world(self):
        self.assertIsNone(self.link.sim_world())

    def test_health_still_lists_the_camera_as_not_served(self):
        self.assertIn('camera', self.api.health()['unsupported'])
        self.assertNotIn('scene', self.api.health())
