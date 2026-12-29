"""The service, launcher and site folder on robot_body (its docs/api_contract.md, S and V rows)."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import sys
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helpers next to the tests, also under -m unittest
import test_motion_provider as fakes  # noqa: E402  (the fake robot; it also sets the import paths)
from body_needed import needs_body  # noqa: E402


class World:
    """The scene routes that read the world are not used here."""

    name, robot = 'none', 'ffw_bg2'

    def sim_time(self):
        return 0.0

    def frame(self, camera):  # a picture of any age: the service must not take it from here
        from robot_body.unified.capabilities.camera import CameraFrame
        return CameraFrame(camera, 2, 2, 'rgb8', bytes(12), 0.0)


def status_of(url, method='GET', headers=None):
    request = urllib.request.Request(url, data=b'{}' if method == 'POST' else None, method=method,
                                     headers=headers or {})
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status
    except urllib.error.HTTPError as err:
        return err.code


@needs_body
class OneService(unittest.TestCase):
    def serve(self):
        from aiworker_robot.service import AiworkerService
        provider, self.driver = fakes.provider(self)
        service = AiworkerService(provider.api, World(), provider)
        service.start()
        self.addCleanup(service.close)
        self.url = 'http://127.0.0.1:%d' % service.port
        return service

    def test_the_routes_are_added_through_the_core_hooks(self):
        from robot_body.unified.api import RobotAPI
        from robot_body.unified.service import RobotService

        from aiworker_robot import service
        self.assertIs(service.AiworkerService.answer, RobotService.answer)
        self.assertIs(service.AiworkerAPI, RobotAPI)  # gripper holding is the core's
        self.assertFalse(hasattr(service, 'HoldingGate'))
        self.assertEqual(self.serve().CAMERA_FORMAT, 'jpeg')

    def test_a_page_of_another_site_cannot_post_for_a_picture(self):
        self.serve()
        origin = {'Origin': 'http://evil.example'}
        self.assertEqual(status_of(self.url + '/camera/head_cam', 'POST', origin), 403)

    def test_a_snapshot_older_than_declared_is_refused(self):
        self.serve()
        frame = self.driver.frame

        def old(name):
            picture = frame(name)
            return type(picture)(picture.name, picture.width, picture.height, picture.encoding, picture.data,
                                 picture.t - 1000.0)

        self.driver.frame = old
        self.assertEqual(status_of(self.url + '/snapshot.png?camera=head_cam'), 503)


@needs_body
class OneLauncher(unittest.TestCase):
    def test_the_launcher_pieces_are_robot_bodys(self):
        from robot_body.launch import serve as shared

        from aiworker_robot import serve
        for name in ('rclpy_importable', 'choose_camera_kind', 'set_agent_ros'):
            self.assertIs(getattr(serve, name), getattr(shared, name), name)

    def test_the_scene_address_is_the_flag_else_the_environment_else_the_default(self):
        from aiworker_robot import serve
        env = {'AIWORKER_SCENE_URL': 'http://elsewhere:9999'}
        self.assertEqual(serve.scene_address(serve.parse_args([]).scene_port, env), 'http://elsewhere:9999')
        self.assertEqual(serve.scene_address(9123, env), 'http://127.0.0.1:9123')
        self.assertEqual(env['AIWORKER_SCENE_URL'], 'http://127.0.0.1:9123')  # the skills read the same one
        self.assertEqual(serve.scene_address(None, {}), 'http://127.0.0.1:22021')

    def test_the_http_cameras_name_their_agent_and_follow_the_address(self):
        from aiworker_robot import site
        for conn in site.camera_connections(kind='http', url='http://elsewhere:9999'):
            self.assertEqual(conn['config']['agent_name'], conn['name'])
            self.assertEqual(conn['config']['url'], 'http://elsewhere:9999/camera/' + conn['name'])


if __name__ == '__main__':
    unittest.main()
