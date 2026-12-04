"""The AI Worker's robot service: robot_body's unified API and HTTP service, plus this robot's routes.

AiworkerService adds the routes this repo had before the unified API, as thin adapters over it:
  GET /scene, GET /snapshot.png?camera=; with motion on also GET /joint_states, /tool_pose,
  POST /move_joints, /move_cartesian (sim/scripts/motion_provider.py answers them).
  GET /health keeps `scene` and `sim_time` next to the unified keys.
and GET /rgbd?camera=: colour, depth, intrinsics and camera pose of one instant (docs/api.md); 501 on a backend
without depth.
POST /camera/<name> (a JPEG) and holding still the lift under a straight line are robot_body's.
"""
import base64
import sys
import zlib
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from robot_body.backend.mujoco import RgbFrame
from robot_body.door import motion_routes
from robot_body.door.http_door import DEFAULT_CAMERA, pil_encode
from robot_body.unified.api import RobotAPI
from robot_body.unified.service import HttpError, RobotService, loopback

from aiworker_robot.skills._rgbd import DEPTH_ENCODING

AiworkerAPI = RobotAPI  # gripper holding (held-still lift, commanded_width) is the core's


class SceneWorld:
    """What the scene routes serve: the scene's name, the robot, its cameras and the graspable items."""

    def __init__(self, driver, name, robot):
        self.driver, self.name, self.robot = driver, name, robot

    def info(self):
        """The /scene body: masses to the gram and positions to the millimetre."""
        items = {name: {'mass_kg': round(item['mass_kg'], 3), 'pos': [round(float(v), 3) for v in item['pos']]}
                 for name, item in self.driver.items().items()}
        return {'scene': self.name, 'robot': self.robot, 'cameras': list(self.driver.camera_names()),
                'items': items, 'ros_bridge': False}

    def frame(self, camera):
        """One frame as the encoders take it; KeyError for a camera the scene does not list."""
        if camera not in self.driver.camera_names():
            raise KeyError(camera)
        frame = self.driver.frame(camera)
        return RgbFrame(frame.data, frame.width, frame.height)

    def rgbd(self, camera):
        """The driver's RGB-D shot; KeyError for a camera the scene does not list."""
        if camera not in self.driver.camera_names():
            raise KeyError(camera)
        return self.driver.rgbd(camera)

    def sim_time(self):
        return float(self.driver.now())


class AiworkerService(RobotService):
    """`motion` (the legacy motion provider) None: the legacy motion routes do not exist."""

    CAMERA_FORMAT = 'jpeg'  # the picture inside POST /camera/<name>

    def __init__(self, api, world, motion=None, host='127.0.0.1', port=0):
        if motion is not None and not loopback(host):  # these routes command the robot
            raise ValueError('motion on the non-loopback host %r is refused: use 127.0.0.1' % host)
        self.world, self.motion = world, motion
        # without motion nothing can be commanded, so the cameras may be served to the network
        super().__init__(api, host, port, allow_remote=motion is None)

    def routes(self):
        """The old routes; the core judges Host and Origin before it calls them."""
        found = [('GET', '/scene', self._scene), ('GET', '/snapshot.png', self._snapshot),
                 ('GET', '/rgbd', self._rgbd_route)]
        if self.motion is not None:
            found += [('GET', path, self._motion_read) for path in motion_routes.GET_ROUTES]
            found += [('POST', path, self._move) for path in motion_routes.COMMANDS]
        return tuple(found)

    def health_extra(self):
        return {'scene': self.world.name, 'sim_time': round(self.world.sim_time(), 3)}

    # ----- the old routes: handler(request, match, query) -> (status, body) -----
    def _scene(self, request, match, query):
        return 200, self.world.info()

    def _snapshot(self, request, match, query):
        camera = parse_qs(query).get('camera', [DEFAULT_CAMERA])[0]
        try:
            frame = self.api.camera_frame(camera)  # declared, served and not too old
        except KeyError as err:
            raise HttpError(404, 'unknown camera %r' % camera) from err
        return 200, pil_encode(frame, 'PNG')

    def _rgbd_route(self, request, match, query):
        return 200, self._rgbd(parse_qs(query).get('camera', [DEFAULT_CAMERA])[0])

    def _rgbd(self, camera):
        """The /rgbd body: the picture as JPEG, the depth packed, both base64."""
        try:
            shot = self.world.rgbd(camera)
        except KeyError as err:
            raise HttpError(404, 'unknown camera %r' % camera) from err
        except NotImplementedError as err:
            raise HttpError(501, str(err)) from err
        jpeg = pil_encode(RgbFrame(shot.rgb, shot.width, shot.height), 'JPEG')
        depth = zlib.compress(shot.depth, 1)  # level 1: fast, and flat surfaces still shrink well
        return {'camera': shot.camera, 'width': shot.width, 'height': shot.height, 'sim_time': round(shot.t, 6),
                'frame': self.api.driver.base_name, 'rgb': base64.b64encode(jpeg).decode('ascii'),
                'depth': {'encoding': DEPTH_ENCODING, 'unit': 'm', 'data': base64.b64encode(depth).decode('ascii')},
                'intrinsics': shot.intrinsics, 'camera_pose': shot.pose}

    def _motion_read(self, request, match, query):
        body, status = motion_routes.get_reply(self.motion, urlsplit(request.path).path, query)
        return status, body

    def _move(self, request, match, query):
        path = urlsplit(request.path).path
        # motion_routes reads the body itself, with its own limit and content type rule
        body, status = motion_routes.post_reply(self.motion, path, request.headers, request.rfile)
        return status, body


def card_service(api):
    """The service as sim/scripts/scene_server.py builds it with MOTION=1, for make check-robot."""
    scripts = str(Path(__file__).resolve().parents[1] / 'sim' / 'scripts')  # motion_provider lives there
    if scripts not in sys.path:
        sys.path.append(scripts)
    import motion_provider  # noqa: PLC0415  (only the card needs it from here)

    scene_file = getattr(api.driver, 'scene_file', None)  # the fake driver has no scene
    world = SceneWorld(api.driver, Path(scene_file).stem if scene_file else '', api.declaration.variant)
    return AiworkerService(api, world, motion_provider.MotionProvider(api))
