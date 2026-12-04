"""The AI Worker's robot service: robot_body's unified API and HTTP service, plus this robot's additions.

AiworkerAPI adds two things the core does not know:
  - a straight line holds the joints that carry the arm (the lift) still while it runs;
  - GET /state also gives `commanded_width` of every gripper at rest (a gripper that stopped short of its
    command holds something).
AiworkerService adds the routes this repo had before the unified API, as thin adapters over it:
  GET /scene, GET /snapshot.png?camera=, POST /camera/<name>; with motion on also GET /joint_states,
  GET /tool_pose, POST /move_joints, POST /move_cartesian (sim/scripts/motion_provider.py answers them).
  GET /health keeps `scene` and `sim_time` next to the unified keys.
and GET /rgbd?camera=: colour, depth, intrinsics and camera pose of one instant (docs/api.md); 501 on a backend
without depth.
"""
import base64
import json
import zlib
from urllib.parse import parse_qs, urlsplit

from robot_body.backend.mujoco import RgbFrame
from robot_body.door import motion_routes
from robot_body.door.http_door import CAMERA_PREFIX, DEFAULT_CAMERA, pil_encode
from robot_body.unified.api import RobotAPI
from robot_body.unified.execute import Gate
from robot_body.unified.service import LOG, HttpError, RobotService, _loopback
from robot_body.unified.tasks import LinearTask

from aiworker_robot.skills._rgbd import DEPTH_ENCODING


def _still(task):
    """Parts a task does not move but needs to stay where they are."""
    return getattr(task, 'still', frozenset())


class HoldingGate(Gate):
    """The core Gate, plus held-still parts: two commands may hold the same one, none may move it."""

    def claim(self, run):
        with self.lock:  # re-entrant: the core claim below takes it again
            clash = any(_still(other.task) & run.task.parts or _still(run.task) & other.task.parts
                        for other in self.runs)
            if clash and not self.estopped:
                return 'busy'
            return super().claim(run)


class AiworkerAPI(RobotAPI):
    def __init__(self, declaration, driver, log=None):
        super().__init__(declaration, driver, log)
        self._gate = HoldingGate()

    def _check_measured(self, task, state):
        super()._check_measured(task, state)
        holding = getattr(self.driver, 'holding_joints', None)
        if holding and isinstance(task, LinearTask):  # the lift must not move under the line
            task.still = frozenset('joint:%s' % name for name in holding(task.record.arm))

    def busy_parts(self):
        """The parts ("joint:<name>", "gripper:<name>") the running commands move."""
        with self._gate.lock:
            return set().union(*(run.task.parts for run in self._gate.runs))

    def state(self):
        body = super().state()
        widths = getattr(self.driver, 'commanded_widths', None)
        if widths:
            busy = self.busy_parts()  # the command of a moving gripper is only a step on the way
            for name, width in widths().items():
                if 'gripper:%s' % name not in busy and name in body['gripper']:
                    body['gripper'][name]['commanded_width'] = width
        return body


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

    def __init__(self, api, world, motion=None, host='127.0.0.1', port=0, encode=pil_encode):
        if motion is not None and not _loopback(host):  # these routes command the robot
            raise ValueError('motion on the non-loopback host %r is refused: use 127.0.0.1' % host)
        self.world, self.motion, self.encode = world, motion, encode
        # without motion nothing can be commanded, so the cameras may be served to the network
        super().__init__(api, host, port, allow_remote=motion is None)

    def answer(self, request, method):
        """A legacy route here, else the unified service."""
        url = urlsplit(request.path)
        handler = self._get_legacy(url) if method == 'GET' else self._post_legacy(url)
        if handler is None:
            super().answer(request, method)
            return
        try:
            self.check_host(request, method, url.path)  # the old routes follow the same rule
            status, body = handler(request)
        except HttpError as err:
            status, body = err.status, {'error': str(err)}
        except Exception as err:  # noqa: BLE001  (the robot or a camera cannot be read)
            LOG.warning('%s %s: %s', method, url.path, err)
            status, body = 503, {'error': str(err)}
        self._reply(request, status, body, 'image/png' if isinstance(body, bytes) else 'application/json')

    @staticmethod
    def _reply(request, status, body, kind):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        try:
            request.send_response(status)
            request.send_header('Content-Type', kind)
            request.send_header('Content-Length', str(len(data)))
            request.end_headers()
            request.wfile.write(data)
        except OSError:  # the client went away
            LOG.info('%s: the client left before the reply', request.path)

    # ----- the old routes -----
    def _get_legacy(self, url):
        if url.path == '/health':
            return lambda request: (200, self._health())
        if url.path == '/scene':
            return lambda request: (200, self.world.info())
        if url.path == '/snapshot.png':
            camera = parse_qs(url.query).get('camera', [DEFAULT_CAMERA])[0]
            return lambda request: (200, self.encode(self._frame(camera), 'PNG'))
        if url.path == '/rgbd':
            camera = parse_qs(url.query).get('camera', [DEFAULT_CAMERA])[0]
            return lambda request: (200, self._rgbd(camera))
        if self.motion is not None and url.path in motion_routes.GET_ROUTES:
            return lambda request: self._swap(motion_routes.get_reply(self.motion, url.path, url.query))
        return None

    def _post_legacy(self, url):
        if url.path.startswith(CAMERA_PREFIX) and not url.path.endswith('.png'):
            return lambda request: self._camera_json(request, url.path[len(CAMERA_PREFIX):])
        if self.motion is not None and url.path in motion_routes.COMMANDS:
            return lambda request: self._move(request, url.path)
        return None

    @staticmethod
    def _swap(reply):
        """(body, status) of motion_routes as (status, body)."""
        body, status = reply
        return status, body

    def _health(self):
        return {**self.api.health(), 'scene': self.world.name, 'sim_time': round(self.world.sim_time(), 3)}

    def _frame(self, camera):
        try:
            return self.world.frame(camera)
        except KeyError as err:
            raise HttpError(404, 'unknown camera %r' % camera) from err

    def _rgbd(self, camera):
        """The /rgbd body: the picture as JPEG, the depth packed, both base64."""
        try:
            shot = self.world.rgbd(camera)
        except KeyError as err:
            raise HttpError(404, 'unknown camera %r' % camera) from err
        except NotImplementedError as err:
            raise HttpError(501, str(err)) from err
        jpeg = self.encode(RgbFrame(shot.rgb, shot.width, shot.height), 'JPEG')
        depth = zlib.compress(shot.depth, 1)  # level 1: fast, and flat surfaces still shrink well
        return {'camera': shot.camera, 'width': shot.width, 'height': shot.height, 'sim_time': round(shot.t, 6),
                'frame': self.api.driver.base_name, 'rgb': base64.b64encode(jpeg).decode('ascii'),
                'depth': {'encoding': DEPTH_ENCODING, 'unit': 'm', 'data': base64.b64encode(depth).decode('ascii')},
                'intrinsics': shot.intrinsics, 'camera_pose': shot.pose}

    def _camera_json(self, request, camera):
        self._body(request)  # the body is not used; unread it would break the reply
        frame = self._frame(camera)
        jpeg = base64.b64encode(self.encode(frame, 'JPEG')).decode('ascii')
        return 200, {'rgb': jpeg, 'width': frame.width, 'height': frame.height}

    def _move(self, request, path):
        origin = request.headers.get('Origin')  # a page of another web site must not command the robot
        if origin and not _loopback(urlsplit(origin).hostname or ''):
            self._body(request)
            raise HttpError(403, 'requests from another web site are refused')
        return self._swap(motion_routes.post_reply(self.motion, path, request.headers, request.rfile))
