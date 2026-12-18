"""The ROS side of the SG2 sim: a SimBackend over MujocoLink, and the start of robot_body's bridge (job C2, rule R14).

Owner decision (2026-12-08): the SG2 sim publishes ROS like the real robot, by default. robot_body's `simros` bridge knows no
robot: it publishes what profile/ffw_sg2.yaml declares (`contract` and `cameras`: /joint_states, /odom, /scan, /tf, /estop/state,
the compressed colour and wrist depth images) and hands the controllers' joint_trajectory messages to a SimBackend. This file is
that backend for MujocoLink, plus `start_sim_ros`, which `python -m aiworker_robot.real --link mujoco` calls.

What each backend method reads or does:
  joint_positions        the link's newest sample (the physics thread's, 100 Hz), every profile joint;
  apply_joint_trajectory MujocoLink.send_trajectory: the goal runs in SIM time and the call returns at once (it never waits);
  camera_rgb/_depth      the world's own render (MujocoWorld.rgbd), depth as uint16 millimetres (0 = no reading);
  estop                  the service's e-stop latch (RealApi), so a ROS trajectory is refused while it is latched;
  odom / scan            the base link of BA1 (BaseLink: has_base, base_pose, scan); None while the link has no base.

The ROS command path is the real controllers' topic, not the service's HTTP one: the bridge checks the profile limits and the
estop, but the service's Arm and per-command step clip do not apply (on the robot too, any ROS node can publish to a controller).
The sim's ROS domain is isolated from the real robot (domain 40 + slot, loopback, no Zenoh) before rclpy starts (start_ros_sim).
"""
import logging
import threading
import time
from pathlib import Path

import numpy

from .link import REJECTED, LinkError
from .link import TrajectoryPoint as LinkPoint

try:  # robot_body without the simros package (an older checkout) leaves the sim without ROS, and says so
    from robot_body.simros import Odom, Scan, start_ros_sim
    from robot_body.simros import status as simros_status
except ImportError:
    Odom = Scan = start_ros_sim = simros_status = None

LOG = logging.getLogger('aiworker_robot.real')
SHOT_REUSE_S = 0.05  # the colour and the depth timers of one camera fire within this: they share one render
MM_PER_M = 1000.0
MAX_MM = 65535  # a uint16 reading
NODE_NAME = 'aiworker_sim_ros'


class MujocoSimBackend:
    """robot_body's SimBackend over a RosLink with a sim world (MujocoLink). `estop` is a function returning True while latched."""

    def __init__(self, link, estop=None):
        self.link = link
        self._estop = estop or (lambda: False)
        self.last_error = ''  # why the latest trajectory was not started ('' = it was)
        self.last_goal = None  # the goal of the latest trajectory (the bridge does not wait for it)
        self._shots = {}  # {camera: (monotonic time, RgbdShot)} the latest render of each camera
        self._shot_lock = threading.Lock()

    # ----- the joints -----
    def joint_positions(self):
        """{joint: position} of the link's newest sample, or None before the first one."""
        sample = self.link.sample()
        return None if sample is None else dict(sample.positions)

    def apply_joint_trajectory(self, controller, joint_names, points):
        """Start the trajectory on the link and return; a refusal is remembered in `last_error`, never raised to ROS."""
        names = list(joint_names)
        link_points = [LinkPoint(dict(zip(names, point.positions)), point.time_from_start) for point in points]
        try:
            self.last_goal = self.link.send_trajectory(controller, names, link_points)  # sim time; does not wait for the goal
        except LinkError as err:
            self.last_error = str(err)
            LOG.warning('ROS trajectory for %s not started: %s', controller, err)
            return
        outcome = self.last_goal.wait(0)  # a controller that does not own a joint ends the goal at once
        self.last_error = outcome.message if outcome is not None and outcome.status == REJECTED else ''
        if self.last_error:
            LOG.warning('ROS trajectory for %s rejected: %s', controller, self.last_error)

    # ----- the cameras -----
    def camera_rgb(self, camera):
        """(H, W, 3) uint8 of the camera now, or None for a camera the world does not have."""
        shot = self._shot(camera)
        if shot is None:
            return None
        return numpy.frombuffer(shot.rgb, dtype=numpy.uint8).reshape(shot.height, shot.width, 3)

    def camera_depth(self, camera):
        """(H, W) uint16 millimetres (0 = no reading) of the camera now, or None."""
        shot = self._shot(camera)
        if shot is None:
            return None
        metres = numpy.frombuffer(shot.depth, dtype='<f4').reshape(shot.height, shot.width)  # float32 metres, 0 = nothing
        millimetres = numpy.rint(metres * MM_PER_M)
        millimetres[~numpy.isfinite(millimetres) | (millimetres < 0) | (millimetres > MAX_MM)] = 0  # no reading, never a wrap
        return millimetres.astype(numpy.uint16)

    def _shot(self, camera):
        """The RgbdShot of `camera`; one render serves the colour and depth timers that fire together."""
        world = self.link.sim_world()
        if world is None:  # a robot, not a sim: no pictures from here
            return None
        with self._shot_lock:
            cached = self._shots.get(camera)
            if cached is not None and time.monotonic() - cached[0] < SHOT_REUSE_S:
                return cached[1]
            try:
                shot = world.rgbd(camera)
            except KeyError:  # a camera the scene does not have
                return None
            self._shots[camera] = (time.monotonic(), shot)
            return shot

    # ----- the base and the safety -----
    def odom(self):
        return base_odom(self.link)

    def scan(self):
        return base_scan(self.link)

    def estop(self):
        """True while the service's e-stop is latched; True too when the latch cannot be read (nothing moves on a doubt)."""
        try:
            return bool(self._estop())
        except Exception:  # noqa: BLE001  (any failure to read the latch: fail safe)
            LOG.exception('the e-stop latch could not be read: treated as latched')
            return True


# ----- BA1 PLUG POINT: the only two functions that know the base link -----
def _has_base(link):
    """True when the link drives a base (BA1's BaseLink.has_base(); a link without that method has none)."""
    has_base = getattr(link, 'has_base', None)
    return callable(has_base) and bool(has_base())


def base_odom(link):
    """The base's Odom (x, y, yaw, speeds) from the link's BaseState, or None: no base link yet, or no pose reported yet."""
    if not _has_base(link):
        return None
    try:
        state = link.base_pose()  # BaseState(x, y, yaw, vx, vy, wz, stamp)
    except LinkError:
        return None
    return None if state is None else Odom(state.x, state.y, state.yaw, state.vx, state.vy, state.wz)


def base_scan(link):
    """The lidar's Scan from the link's BaseScan (ranges + angle_min + angle_increment), or None as above."""
    if not _has_base(link):
        return None
    try:
        sweep = link.scan()  # BaseScan(ranges, angle_min, angle_increment, range_min, range_max, stamp)
    except LinkError:
        return None
    if sweep is None or not sweep.ranges:
        return None
    angle_max = sweep.angle_min + (len(sweep.ranges) - 1) * sweep.angle_increment
    return Scan(sweep.angle_min, angle_max, sweep.range_min, sweep.range_max, tuple(sweep.ranges))


# ----- the start -----
def estop_of(api):
    """The e-stop reader of a RealApi: its safety state's `estopped`."""
    return lambda: bool(api.safety()['estopped'])


class _Off:
    """RosStatus stand-in for a robot_body that has no simros package."""

    on, domain = False, None

    def __init__(self, reason):
        self.reason = reason

    def line(self):
        return 'ROS: off (%s)' % self.reason


def _own_node():
    """The rclpy node of the sim. rclpy.init(NO signal handlers): the service's own SIGTERM/SIGINT handling must stay."""
    import rclpy  # noqa: PLC0415  (only a start with ROS on gets here: rclpy_available was true)
    from rclpy.signals import SignalHandlerOptions  # noqa: PLC0415
    if not rclpy.ok():
        rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    return rclpy.create_node(NODE_NAME)


def start_sim_ros(link, estop, profile_name, profile_dir=None, env=None, status_file=None, node_factory=None,
                  hooks=None, log=print):
    """Start the bridge for `link` unless ROS is off; returns (status, bridge or None) and never raises.

    The process environment is made isolated before rclpy starts (robot_body's start_ros_sim, which also runs assert_isolated).
    `status.line()` is printed and, with `status_file`, written there for `make run` (its ros_cmd reads it)."""
    return start_bridge(lambda body: MujocoSimBackend(link, estop), profile_name, profile_dir, env, status_file, node_factory,
                        hooks, log)


def start_bridge(make_backend, profile_name, profile_dir=None, env=None, status_file=None, node_factory=None, hooks=None,
                 log=print):
    """The start every sim of this repo shares: `make_backend(profile)` gives the SimBackend of the profile `profile_name`.

    Returns (status, bridge or None) and never raises: a missing simros, a bad profile or a backend that cannot be made is the
    `ROS: off (reason)` words, and the HTTP service goes on. Words are printed and, with `status_file`, written there."""
    try:
        if start_ros_sim is None:
            status, bridge = _Off('robot_body has no simros package'), None
        else:
            from .. import profile as facts  # noqa: PLC0415
            body = with_overview_camera(facts.load_body(profile_name, profile_dir))
            if node_factory is None and simros_status.rclpy_available():  # without rclpy robot_body says so itself
                node_factory = _own_node
            status, bridge = start_ros_sim(body, make_backend(body), env=env, node_factory=node_factory, hooks=hooks, log=log)
    except Exception as err:  # noqa: BLE001  (ROS must never stop the HTTP service: a bad profile is a reason)
        status, bridge = _Off('%s: %s' % (type(err).__name__, str(err).split('\n')[0])), None
    _announce(status, status_file)
    return status, bridge


OVERVIEW_TOPIC = '/sim_overview/color/image_rect_raw'  # the same topic as site_connections.yaml `sim_only.overview`


def with_overview_camera(body):
    """The profile body of a SIM start: the robot's cameras plus the sim-only overview (a view of the scene from outside).

    The profile file stays the real robot's facts (it has no such camera, tests pin that); only the copy the bridge publishes
    from gets the extra camera. A profile that already declares an overview (the BG2's) is returned as it is."""
    if any(cam.name == 'overview' for cam in body.cameras):
        return body
    from dataclasses import replace  # noqa: PLC0415
    from robot_body.profile.schema import CameraSpec, Fact  # noqa: PLC0415
    ref = 'sim only: the sim\'s fourth camera, not in the profile of the real robot (aiworker_robot/configs/site_connections.yaml)'
    overview = CameraSpec('overview', Fact(OVERVIEW_TOPIC, 'assumed', ref), Fact([640, 480], 'assumed', ref))
    return replace(body, cameras=tuple(body.cameras) + (overview,))


def off(reason, status_file=None):
    """(status, None) of a start that never reaches the bridge, announced like the others (`ROS: off (reason)`)."""
    status = _Off(reason)
    _announce(status, status_file)
    return status, None


def _announce(status, status_file):
    """Print the verdict words and leave them where `make run` reads them."""
    print(status.line(), flush=True)
    if status_file:
        target = Path(status_file)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(status.line() + '\n', encoding='utf-8')


def sim_domain_of(profile_name, profile_dir=None):
    """The ROS domain of the sim of this profile (40 + its port slot): what the isolation gives, for scripts that start the agent."""
    from robot_body.simros import isolation_env  # noqa: PLC0415
    from .. import profile as facts  # noqa: PLC0415
    return int(isolation_env(facts.load_body(profile_name, profile_dir), base_env={})['ROS_DOMAIN_ID'])


def stop_sim_ros(bridge):
    """Release the node of a running bridge (rclpy shutdown); a no-op for None."""
    if bridge is None:
        return
    try:
        bridge.transport.shutdown()
    except Exception:  # noqa: BLE001  (the process is ending: a failed shutdown must not hide the real exit)
        LOG.exception('the ROS node did not shut down cleanly')


def main(argv=None):
    """`python -m aiworker_robot.real.sim_ros_backend domain [PROFILE]` prints the sim's ROS domain (run_scene.sh uses it)."""
    import sys  # noqa: PLC0415
    words = list(sys.argv[1:] if argv is None else argv)
    if not words or words[0] != 'domain':
        print('usage: python -m aiworker_robot.real.sim_ros_backend domain [PROFILE]', file=sys.stderr)
        return 2
    try:
        print(sim_domain_of(words[1] if len(words) > 1 else 'ffw_sg2'))
    except Exception as err:  # noqa: BLE001  (a script reads stdout: the reason goes to stderr, the exit code says no)
        print('no sim domain: %s' % err, file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    import sys
    sys.exit(main())
