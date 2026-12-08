"""python -m aiworker_robot.real --port 9010 [--host 127.0.0.1] [--profile ffw_sg2] [--link ros2|fake]

Starts the real robot motion service DISARMED. `--link ros2` (the default) opens rclpy and talks to the robot's
controllers: only the run wiring (`make run`, docs/real_robot.md) does that. `--link fake` serves a robot in memory,
for trying the skills and the dashboard with no robot at all.
"""
import argparse
import importlib
import logging
import os
import signal
import sys
from pathlib import Path

from robot_body.unified.service import loopback

from .api import RealApi
from .link import FakeLink
from .profile import RealProfileError, load_real_profile
from .ros2_link import Ros2Link
from .safety import SafetyConfig, SafetyConfigError
from .service import RealService

DEFAULT_PROFILE = 'ffw_sg2'
DEFAULT_LATCH_DIR = Path(__file__).resolve().parents[2] / 'sim' / 'out'  # git-ignored, as the sim's latch
DEFAULTS = SafetyConfig()  # the contract's numbers, shown in --help


def parse_args(argv=None):
    parser = argparse.ArgumentParser(prog='python -m aiworker_robot.real', description=__doc__.split('\n\n')[0])
    parser.add_argument('--host', default='127.0.0.1', help='loopback only (default 127.0.0.1)')
    parser.add_argument('--port', type=int, required=True, help='port of the service (the run wiring uses 9010)')
    parser.add_argument('--profile', default=os.environ.get('AIWORKER_PROFILE') or DEFAULT_PROFILE,
                        help='profile/<name>.yaml with the joint limits (default: AIWORKER_PROFILE or ffw_sg2)')
    parser.add_argument('--profile-dir', default=None, help='folder of the profile files (default: the repo\'s)')
    parser.add_argument('--link', choices=('ros2', 'fake'), default='ros2',
                        help='ros2 = the robot (needs rclpy); fake = a robot in memory, nothing is reached')
    parser.add_argument('--step-limit-rad', type=float, default=DEFAULTS.step_rad, help='largest joint step per command')
    parser.add_argument('--step-limit-m', type=float, default=DEFAULTS.step_m, help='largest lift step per command')
    parser.add_argument('--max-speed-rad-s', type=float, default=DEFAULTS.max_speed_rad_s, help='joint speed limit')
    parser.add_argument('--max-speed-m-s', type=float, default=DEFAULTS.max_speed_m_s, help='lift speed limit')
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
    config = SafetyConfig(step_rad=args.step_limit_rad, step_m=args.step_limit_m,
                          max_speed_rad_s=args.max_speed_rad_s, max_speed_m_s=args.max_speed_m_s, stale_s=args.stale_s)
    profile = load_real_profile(args.profile, args.profile_dir)
    kinematics = _factory(args.kinematics)(profile) if args.kinematics else None
    link = FakeLink(profile.joint_names()) if args.link == 'fake' else Ros2Link(profile.controllers)
    latch_dir = Path(args.latch_dir)
    latch_dir.mkdir(parents=True, exist_ok=True)
    api = RealApi(profile, link, config, kinematics, latch_dir, name=args.link)
    try:
        return api, RealService(api, args.host, args.port)
    except Exception:
        api.close()
        raise


def _factory(spec):
    """The callable named by 'module:factory'."""
    module, _, name = spec.partition(':')
    if not name:
        raise ValueError('--kinematics needs module:factory, got %r' % spec)
    return getattr(importlib.import_module(module), name)


def _leave(signum, frame):
    raise KeyboardInterrupt


def main(argv=None):
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(message)s')
    try:
        api, service = build(args)
    except (ValueError, RealProfileError, SafetyConfigError, OSError, RuntimeError, ImportError) as err:
        print('FAILED real robot service: %s' % err, flush=True)
        return 1
    signal.signal(signal.SIGTERM, _leave)  # a stop of the container ends like Ctrl-C: goals cancelled, link closed
    if args.link == 'fake':
        print('WARNING: --link fake: a robot in memory, NO robot is connected', flush=True)
    print('real robot service (%s link, profile %s) on http://%s:%d, DISARMED: arm it with robot_arm / POST /arm'
          % (args.link, args.profile, args.host, service.port), flush=True)
    try:
        service.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        service.close()
        api.close()  # cancels what runs and closes the link
    return 0


if __name__ == '__main__':
    sys.exit(main())
