"""RealService: the HTTP service of the real robot, loopback only.

It is robot_body's RobotService (GET /state, /health, /capabilities, POST /command, /cancel, /estop, /estop/clear:
the protocol of the sim scene server) over a RealApi, plus:
  GET  /safety   -> {armed, estopped, stale, link, step_limit_rad, max_speed_rad_s, ...}
  POST /arm      -> {success, message}     (JSON content type needed: a web form cannot arm the robot)
  POST /disarm   -> {success, message}
  POST /stop     -> {success, message}     (cancel the running goals; the controllers hold)
  GET  /tool_pose?arm=left                 (the old query form that MotionClient.tool_pose uses)
  POST /base/move {vx, vy, wz, duration_s} -> a Result (needs Arm; caps clipped and reported; lidar stop; watchdog)
  POST /base/stop                           -> {success, message}   (also done by /stop, /cancel, /disarm, /estop)
  GET  /base/state                          -> pose, velocity, limits, last limit hit, nearest obstacle (501: no base on the link)
  GET  /scan                                -> the merged lidar scan in base_link (501: no lidar on the link)
On the robot the map and `/lidar/<name>` routes answer 404 and the camera and scene routes (GET /scene, /rgbd, /snapshot.png,
/camera/<name>.png) answer 501 `unsupported`: this service moves the arms, lift, head and grippers only. On a sim link
(--link mujoco) the scene routes and the cameras answer from the simulated world, with the JSON of the scene server.
"""
import json
import threading
from urllib.parse import parse_qs

from robot_body.sim_rate import health_fields
from robot_body.unified.service import HttpError, RobotService

from ..service import SceneRoutes
from .api import UNSUPPORTED_SCENE

JSON = 'application/json'
POLL_S = 0.05  # how often the server loop looks for a shutdown request (the library default is 0.5 s)


class RealService(SceneRoutes, RobotService):
    """Never allow_remote: these routes can move a robot, so the host must be loopback.

    `world` is the SceneWorld of a sim link (MujocoLink); None on the robot, where the scene routes answer 501."""

    def __init__(self, api, host='127.0.0.1', port=0, world=None):
        self.world = world
        super().__init__(api, host, port, allow_remote=False)  # ValueError for a non-loopback host

    def scene_world(self):
        if self.world is None:
            raise HttpError(501, UNSUPPORTED_SCENE)
        return self.world

    def start(self):
        """Serve in a background thread (looks for a shutdown every POLL_S: a safety service ends quickly)."""
        self._thread = threading.Thread(target=self._server.serve_forever, args=(POLL_S,), daemon=True)
        self._thread.start()

    def serve_forever(self):
        """Serve in the calling thread until close()."""
        self._server.serve_forever(POLL_S)

    def routes(self):
        return (('GET', '/safety', self._safety), ('GET', '/tool_pose', self._tool_pose),
                ('POST', '/arm', self._arm), ('POST', '/disarm', self._disarm), ('POST', '/stop', self._stop),
                ('POST', '/base/move', self._base_move), ('POST', '/base/stop', self._base_stop),
                ('GET', '/base/state', self._base_state), ('GET', '/scan', self._scan),
                *self.scene_routes())

    def health_extra(self):
        extra = {'service': 'real robot motion service'}
        if self.world is not None:  # the sim says which scene it runs and how far its clock is
            extra.update(scene=self.world.name, sim_time=round(self.world.sim_time(), 3))
        extra.update(health_fields(self.api.link))  # sim_rate and sim_rate_achieved: the sim link only, a real link adds nothing
        return extra

    # ----- the routes: handler(request, match, query) -> (status, body) -----
    def _safety(self, request, match, query):
        return 200, self.api.safety()

    def _tool_pose(self, request, match, query):
        arm = parse_qs(query).get('arm', [''])[0]
        if not arm:
            raise HttpError(400, 'the arm query parameter is required')
        return 200, self.api.tool_pose(arm)

    def _arm(self, request, match, query):
        self.read_body(request)  # always read the body first: an unread one breaks the reply
        if request.headers.get_content_type() != JSON:
            raise HttpError(415, 'send Content-Type: %s' % JSON)
        return 200, self.api.arm()

    def _disarm(self, request, match, query):
        self.read_body(request)
        return 200, self.api.disarm()

    def _stop(self, request, match, query):
        self.read_body(request)
        return 200, self.api.stop()

    # ----- the base: a move is judged like an arm command (a Result), the rest are plain reads -----
    def _base_move(self, request, match, query):
        raw = self.read_body(request)  # always read the body first: an unread one breaks the reply
        if request.headers.get_content_type() != JSON:
            raise HttpError(415, 'send Content-Type: %s' % JSON)
        try:
            params = json.loads(raw)
        except ValueError as err:
            raise HttpError(400, 'send a JSON object {vx, vy, wz, duration_s}') from err
        return 200, self.api.base_move(params).to_dict()

    def _base_stop(self, request, match, query):
        self.read_body(request)
        return 200, self.api.base_stop()

    def _base_state(self, request, match, query):
        return 200, self.api.base_state()

    def _scan(self, request, match, query):
        return 200, self.api.base_scan()
