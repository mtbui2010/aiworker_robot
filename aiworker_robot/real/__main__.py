"""python -m aiworker_robot.real --port 22020 [--host 127.0.0.1] [--profile ffw_sg2] [--link ros2|fake|mujoco] [--scene NAME]

Starts the real robot motion service DISARMED. `--link ros2` (the default) opens rclpy and talks to the robot's
controllers: only the run wiring (`make run`, docs/real_robot.md) does that. `--link fake` serves a robot in memory,
for trying the skills and the dashboard with no robot at all. `--link mujoco` runs the SAME service on the SG2 in MuJoCo
(sim/scenes/sg2/workbench_pick_place.xml, or --scene): the arm, step clip, limits and stop are the robot's, and the scene
routes (/scene, /rgbd, /camera/<name>.png) answer from the simulated world. It needs the sim python (mujoco) and the robot
model (sim/scripts/fetch_models.sh); nothing is reached outside the process.

On `--link mujoco` the sim also publishes the robot's ROS topics by default (job C2, sim_ros_backend.py): `--ros 0` or ROS=0 turns it off,
without rclpy it says `ROS: off (rclpy missing)` and the HTTP service runs as before; the line is printed and, with --ros-status-file, written.
"""
import time
import threading
import argparse
import importlib
import logging
import os
import signal
import sys
from pathlib import Path

from robot_body.shadow.hooks import guard_from_env
from robot_body.sim_rate import resolve_rate
from robot_body.unified.service import loopback

from ..profile import ProfileError, require_fact_tree_dict
from .api import RealApi
from .link import FakeLink
from .profile import RealProfileError, load_real_profile
from .ros2_link import Ros2Link
from ..service import SceneWorld
from .safety import SafetyConfig, SafetyConfigError
from .service import RealService

DEFAULT_PROFILE = 'ffw_sg2'
SIM_KINEMATICS = 'aiworker_robot.real.sg2_kinematics:build'  # what the real run gives the service; the sim link gets it too
DEFAULT_LATCH_DIR = Path(__file__).resolve().parents[2] / 'sim' / 'out'  # git-ignored, as the sim's latch
DEFAULTS = SafetyConfig()  # the contract's numbers, shown in --help


def parse_args(argv=None):
    parser = argparse.ArgumentParser(prog='python -m aiworker_robot.real', description=__doc__.split('\n\n')[0])
    parser.add_argument('--host', default='127.0.0.1', help='loopback only (default 127.0.0.1)')
    parser.add_argument('--port', type=int, required=True, help='port of the service (the run wiring uses 22020)')
    parser.add_argument('--profile', default=os.environ.get('AIWORKER_PROFILE') or DEFAULT_PROFILE,
                        help='profile/<name>.yaml with the joint limits (default: AIWORKER_PROFILE or ffw_sg2)')
    parser.add_argument('--profile-dir', default=None, help='folder of the profile files (default: the repo\'s)')
    parser.add_argument('--link', choices=('ros2', 'fake', 'mujoco'), default='ros2',
                        help='ros2 = the robot (needs rclpy); fake = a robot in memory, nothing is reached; '
                             'mujoco = the robot in MuJoCo (the sim python and the robot model), with the scene routes')
    parser.add_argument('--scene', default=None,
                        help='--link mujoco: a scene of sim/scenes without .xml (default: sg2/workbench_pick_place, the SG2 bench)')
    parser.add_argument('--odom-noise', type=float, default=0.0,
                        help='--link mujoco: relative gaussian error of every odometry step of the base (0 = exact, the default; '
                             'a SLAM try uses a few percent)')
    parser.add_argument('--odom-bias', type=float, nargs=2, metavar=('LINEAR', 'ANGULAR'), default=(0.0, 0.0),
                        help='--link mujoco: a systematic odometry error, a fraction of every step (0.02 0.03 = distances 2 %% and turns 3 %% '
                             'too big): a drift that SLAM has to correct (0 0 = exact, the default)')
    parser.add_argument('--ros', choices=('0', '1'), default=None,
                        help='--link mujoco: 0 = no ROS topics (HTTP only), 1 = publish them like the robot; '
                             'default: the ROS variable, on when it is not 0 (and rclpy is there: else ROS: off (rclpy missing))')
    parser.add_argument('--ros-status-file', default=None,
                        help='--link mujoco: write the line `ROS: on domain N` / `ROS: off (reason)` here (make run reads it)')
    parser.add_argument('--step-limit-rad', type=float, default=DEFAULTS.step_rad, help='largest joint step per command')
    parser.add_argument('--step-limit-m', type=float, default=DEFAULTS.step_m, help='largest lift step per command')
    parser.add_argument('--max-speed-rad-s', type=float, default=DEFAULTS.max_speed_rad_s, help='joint speed limit')
    parser.add_argument('--max-speed-m-s', type=float, default=DEFAULTS.max_speed_m_s, help='lift speed limit')
    parser.add_argument('--min-duration-s', type=float, default=DEFAULTS.min_duration_s, help='no command is timed shorter than this')
    parser.add_argument('--profile-cap-scale', type=float, default=DEFAULTS.profile_cap_scale,
                        help="the profile's max_step and max_velocity are multiplied by this (the SIM raises it to move faster)")
    parser.add_argument('--sim-speed', type=float, default=None,
                        help="SIM only: move this many times the robot's pace (robot_body rule R16, SIM_SPEED, default 3): "
                             'speed limits x factor, minimum command time / factor, the profile caps x factor')
    parser.add_argument('--stale-s', type=float, default=DEFAULTS.stale_s, help='joint state older than this disarms')
    parser.add_argument('--latch-dir', default=os.environ.get('ROBOT_LATCH_DIR') or str(DEFAULT_LATCH_DIR),
                        help='folder of the saved e-stop latch')
    parser.add_argument('--kinematics', default=None,
                        help='module:factory that makes a robot_body ArmKinematics from the RealProfile '
                             '(without it: no tool pose, no straight line)')
    return parser.parse_args(argv)


def build(args):
    """(api, service) from the parsed arguments; ValueError / RealProfileError / SafetyConfigError stop the start."""
    if not loopback(args.host):  # before anything is opened: this service can move a robot
        raise ValueError('host %r is not loopback: the real robot service only listens on 127.0.0.1' % args.host)
    rate = resolve_link_rate(args.link)  # before anything is opened: a real link asked for a rate refuses to start
    faster = args.sim_speed or 1.0  # the real robot never gets a factor
    config = SafetyConfig(step_rad=args.step_limit_rad, step_m=args.step_limit_m,
                          max_speed_rad_s=args.max_speed_rad_s * faster, max_speed_m_s=args.max_speed_m_s * faster,
                          stale_s=args.stale_s, min_duration_s=args.min_duration_s / faster,
                          profile_cap_scale=args.profile_cap_scale * faster)
    profile = load_real_profile(args.profile, args.profile_dir)
    wanted = args.kinematics or (SIM_KINEMATICS if args.link == 'mujoco' else None)  # the sim has the model of the real run
    kinematics = _factory(wanted)(profile) if wanted else None
    link = _make_link(args, profile, rate)
    latch_dir = Path(args.latch_dir)
    latch_dir.mkdir(parents=True, exist_ok=True)
    api = RealApi(profile, link, config, kinematics, latch_dir, name=args.link)
    api.command_guard = guard_from_env(os.environ)  # None without ROBOT_BODY_SHADOW_URL: nothing changes
    try:
        service_class = _service_class(link)
        return api, service_class(api, args.host, args.port, _scene_world(link, args, profile))
    except Exception:
        api.close()
        raise


def _service_class(link):
    """RealService itself; with ROBOT_BODY_SHADOW=1 on a sim link it also has the shadow routes."""
    if os.environ.get('ROBOT_BODY_SHADOW') != '1':
        return RealService  # the default: nothing of the shadow is imported
    from .shadow_hooks import shadow_service_class  # noqa: PLC0415  (needs mujoco and robot_body.shadow)
    return shadow_service_class(link, os.environ)


def resolve_link_rate(link_name):
    """SIM_RATE of the link (robot_body.sim_rate): the MuJoCo sim defaults to 2; any other link is 1 and refuses a factor."""
    return resolve_rate(os.environ, 'sim' if link_name == 'mujoco' else 'real')


def _make_link(args, profile, rate=1.0):
    """The RosLink of --link: the robot, a robot in memory, or the robot in MuJoCo (at `rate` sim s per wall s)."""
    if args.link == 'fake':
        return FakeLink(profile.joint_names(), base=True)  # a point for a base and an empty room for a lidar
    if args.link == 'mujoco':
        from .mujoco_link import MujocoLink  # noqa: PLC0415  (needs mujoco and the robot model: only this link imports it)
        options = {'odom_noise': args.odom_noise, 'odom_bias': tuple(args.odom_bias), 'rate': rate}  # the sim base's odometry is exact unless asked
        return MujocoLink(profile, args.scene, **options) if args.scene else MujocoLink(profile, **options)
    return Ros2Link(profile.controllers)


def _scene_world(link, args, profile):
    """The SceneWorld the scene routes read: the sim link's world; None on the robot (the routes answer 501)."""
    world = link.sim_world()
    return None if world is None else SceneWorld(world, world.name, profile.name)


def start_ros(args, api):
    """(status, bridge) of the sim's ROS side: only `--link mujoco` publishes (the robot's own link is ROS already)."""
    if args.link != 'mujoco':
        return None, None
    if args.ros is not None:  # the flag wins over the ROS variable: robot_body's status reads the variable
        os.environ['ROS'] = args.ros
    from .sim_ros_backend import estop_of, start_sim_ros  # noqa: PLC0415  (numpy and robot_body.simros: a sim start only)
    return start_sim_ros(api.link, estop_of(api), args.profile, args.profile_dir, status_file=args.ros_status_file)


def _factory(spec):
    """The callable named by 'module:factory'."""
    module, _, name = spec.partition(':')
    if not name:
        raise ValueError('--kinematics needs module:factory, got %r' % spec)
    return getattr(importlib.import_module(module), name)


EXIT_LIMIT_S = 3.0  # closing may hang in ROS: the process leaves after this; run_real.sh would kill it after 10 s anyway


def _leave(signum, frame):
    limit = threading.Timer(EXIT_LIMIT_S, _leave_now)
    limit.daemon = True
    limit.start()
    raise KeyboardInterrupt


def _leave_now():
    print('[close] not finished after %g s: leaving now' % EXIT_LIMIT_S, flush=True)
    os._exit(0)


def _close(name, action):
    """One closing step, named before and timed after, so a step that hangs shows in the log."""
    print('[close] %s ...' % name, flush=True)
    began = time.monotonic()
    action()
    print('[close] %s: %.1f s' % (name, time.monotonic() - began), flush=True)


def main(argv=None):
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(message)s')
    try:
        require_fact_tree_dict()  # first: an old robot_body is one clear sentence, not a traceback half way through the start
        api, service = build(args)
    except (ValueError, RealProfileError, SafetyConfigError, OSError, RuntimeError, ImportError, ProfileError) as err:
        print('FAILED real robot service: %s' % err, flush=True)
        return 1
    signal.signal(signal.SIGTERM, _leave)  # a stop of the container ends like Ctrl-C: goals cancelled, link closed
    if args.link == 'fake':
        print('WARNING: --link fake: a robot in memory, NO robot is connected', flush=True)
    print('real robot service (%s link, profile %s) on http://%s:%d, DISARMED: arm it with robot_arm / POST /arm'
          % (args.link, args.profile, args.host, service.port), flush=True)
    _status, bridge = start_ros(args, api)  # prints `ROS: on domain N` or `ROS: off (reason)`; never raises
    try:
        service.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if bridge is not None:
            from .sim_ros_backend import stop_sim_ros  # noqa: PLC0415
            _close('sim ROS', lambda: stop_sim_ros(bridge))
        _close('http server', service.close)
        _close('robot link', api.close)  # disarms, cancels what runs and closes the link
    return 0


if __name__ == '__main__':
    sys.exit(main())
