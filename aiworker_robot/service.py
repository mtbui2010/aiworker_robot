"""The AI Worker's robot service: robot_body's unified API and HTTP service, plus this robot's routes.

AiworkerService adds the routes this repo had before the unified API, as thin adapters over it:
  GET /scene, GET /snapshot.png?camera=; with motion on also GET /joint_states, /tool_pose,
  POST /move_joints, /move_cartesian (sim/scripts/motion_provider.py answers them).
  GET /health keeps `scene` and `sim_time` next to the unified keys.
and GET /rgbd?camera=: colour, depth, intrinsics and camera pose of one instant (docs/api.md); 501 on a backend
without depth.
POST /sim/command ({"cmd": "state" | "reset", ...}) is the Map tab's Sim bar (aiworker_robot/sim_command.py, docs/sim_bar.md);
it exists only when the scene server gives the service a `sim`.
POST /camera/<name> (a JPEG) and holding still the lift under a straight line are robot_body's.
"""
import json
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from robot_body.backend.mujoco import RgbFrame
from robot_body.door import motion_routes
from robot_body.door.http_door import DEFAULT_CAMERA, pil_encode
from robot_body.door.rgbd_route import rgbd_reply
from robot_body.unified.api import RobotAPI
from robot_body.unified.service import HttpError, RobotService, loopback

AiworkerAPI = RobotAPI  # gripper holding (held-still lift, commanded_width) is the core's


SIM_ROUTE = '/sim/command'  # kcare's route for the same thing


class SceneWorld:
    """What the scene routes serve: the scene's name, the robot, its cameras and the graspable items."""

    def __init__(self, driver, name, robot):
        self.driver, self.name, self.robot = driver, name, robot
        self.ros_bridge = False  # True once the scene server has started robot_body's ROS bridge (aiworker_robot/sim_ros.py)

    def info(self):
        """The /scene body: masses to the gram and positions to the millimetre."""
        items = {name: {'mass_kg': round(item['mass_kg'], 3), 'pos': [round(float(v), 3) for v in item['pos']]}
                 for name, item in self.driver.items().items()}
        return {'scene': self.name, 'robot': self.robot, 'cameras': list(self.driver.camera_names()),
                'items': items, 'ros_bridge': bool(self.ros_bridge)}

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

    @property
    def base_name(self):
        """The frame the camera poses of /rgbd are given in."""
        return self.driver.base_name


class SceneRoutes:
    """The routes that read a scene: GET /scene, /snapshot.png?camera=, /rgbd?camera=.

    The service that has them gives `scene_world()` (a SceneWorld; the real motion service raises 501 when it has none)
    and an `api` whose camera_frame the snapshot uses. AiworkerService and RealService (real/service.py) share them."""

    def scene_world(self):
        """The SceneWorld these routes read."""
        raise NotImplementedError

    def scene_routes(self):
        """(method, path, handler) of the three routes."""
        return [('GET', '/scene', self._scene), ('GET', '/snapshot.png', self._snapshot),
                ('GET', '/rgbd', self._rgbd_route)]

    # ----- the handlers: handler(request, match, query) -> (status, body) -----
    def _scene(self, request, match, query):
        return 200, self.scene_world().info()

    def _snapshot(self, request, match, query):
        self.scene_world()  # the 501 of a service without a scene comes before the camera is looked at
        camera = parse_qs(query).get('camera', [DEFAULT_CAMERA])[0]
        try:
            frame = self.api.camera_frame(camera)  # declared, served and not too old
        except KeyError as err:
            raise HttpError(404, 'unknown camera %r' % camera) from err
        return 200, pil_encode(frame, 'PNG')

    def _rgbd_route(self, request, match, query):
        world = self.scene_world()
        camera = parse_qs(query).get('camera', [DEFAULT_CAMERA])[0]
        return 200, rgbd_reply(world.rgbd, camera, world)  # robot_body's body, 404 and 501


class AiworkerService(SceneRoutes, RobotService):
    """`motion` (the legacy motion provider) None: the legacy motion routes do not exist."""

    CAMERA_FORMAT = 'jpeg'  # the picture inside POST /camera/<name>

    def __init__(self, api, world, motion=None, host='127.0.0.1', port=0, sim=None):
        if motion is not None and not loopback(host):  # these routes command the robot
            raise ValueError('motion on the non-loopback host %r is refused: use 127.0.0.1' % host)
        if sim is not None and not loopback(host):  # a reset moves the world: the same rule as the motion routes
            raise ValueError('the sim command on the non-loopback host %r is refused: use 127.0.0.1' % host)
        self.world, self.motion, self.sim = world, motion, sim  # sim: the SimCommands of the Sim bar, or None (no route)
        # without motion nothing can be commanded, so the cameras may be served to the network
        super().__init__(api, host, port, allow_remote=motion is None)

    def scene_world(self):
        return self.world

    def routes(self):
        """The old routes; the core judges Host and Origin before it calls them."""
        found = self.scene_routes()
        if self.motion is not None:
            found += [('GET', path, self._motion_read) for path in motion_routes.GET_ROUTES]
            found += [('POST', path, self._move) for path in motion_routes.COMMANDS]
        if self.sim is not None:
            found.append(('POST', SIM_ROUTE, self._sim_command))
        return tuple(found)

    def health_extra(self):
        return {'scene': self.world.name, 'sim_time': round(self.world.sim_time(), 3)}

    # ----- the old routes of the motion provider and the Sim bar -----
    def _sim_command(self, request, match, query):
        """The Sim bar's message: a JSON object with `cmd`; the answer is SimCommands'."""
        raw = self.read_body(request)  # at most 64 KiB, else 413
        if request.headers.get_content_type() != 'application/json':
            raise HttpError(415, 'send Content-Type: application/json')
        try:
            command = json.loads(raw)
            command.get('cmd')  # an AttributeError when it is not an object
        except (ValueError, AttributeError) as err:
            raise HttpError(400, 'send a JSON object') from err
        return 200, self.sim.handle(command)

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
