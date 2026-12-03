"""Launcher: serve robot_agent's API for aiworker_robot.

    python -m aiworker_robot.serve [--port 8211] [--host 127.0.0.1] [--scene-port 9011]
                                   [--run-dir DIR | --config-dir DIR] [--camera-kind auto|ros_topic|http]

The scene server (sim/scripts/scene_server.py) must run on --scene-port: the skills and the camera
connections talk to it. Without --config-dir the site folder is written under --run-dir.
Cameras: ros_topic = live streams of the images the scene server publishes (needs rclpy in this process: the ROS
release sourced); http = frames polled 5 a second, no ROS. auto (default) = ros_topic when rclpy imports, else http.
"""
import argparse
import os
import sys
import tempfile
from pathlib import Path

from aiworker_robot import site  # plain package module, imports no robot_agent


DEFAULT_API_PORT = 8211  # sim API port of slot 1, mode mujoco (robot_body ports; the Makefile passes the real value)


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--host', default='127.0.0.1')
    ap.add_argument('--port', type=int, default=DEFAULT_API_PORT)
    ap.add_argument('--scene-port', type=int, default=site.DEFAULT_SCENE_PORT)
    ap.add_argument('--run-dir', default=None, help='where the site folder is written (default: a temp folder)')
    ap.add_argument('--config-dir', default=None, help='use this existing config folder instead of writing one')
    ap.add_argument('--camera-kind', default='auto', choices=('auto',) + site.KINDS,
                    help='camera connections written to the site folder (default auto: ros_topic when rclpy imports, else http)')
    return ap.parse_args(argv)


def rclpy_importable():
    """True when rclpy (the sourced ROS release) can be imported in this process."""
    try:
        import rclpy  # noqa: F401, PLC0415
    except ImportError:
        return False
    return True


def choose_camera_kind(requested, rclpy_ok):
    """auto -> ros_topic with rclpy, else http; an explicit ros_topic without rclpy is an error (no silent fallback)."""
    if requested == 'auto':
        return 'ros_topic' if rclpy_ok else 'http'
    if requested == 'ros_topic' and not rclpy_ok:
        raise SystemExit('--camera-kind ros_topic needs rclpy: source /opt/ros/<release>/setup.bash (or use --camera-kind http)')
    return requested


def set_agent_ros(kind, env=os.environ):
    """robot_agent starts its ROS node only for ros_topic cameras; call this before robot_agent is imported."""
    env['ROBOT_AGENT_ROS'] = 'on' if kind == 'ros_topic' else env.get('ROBOT_AGENT_ROS', 'off')  # http: no ROS on a sim host


def build_app(config_dir, scene_port):
    """Create the robot_agent app for this package; the skills read the scene server address from the env."""
    os.environ.setdefault('AIWORKER_SCENE_URL', 'http://127.0.0.1:%d' % scene_port)
    from robot_agent.app_factory import create_app  # imported late: after ROBOT_AGENT_ROS is set
    return create_app('aiworker_robot', config_dir=Path(config_dir), location=site.SITE)


def main(argv=None):
    args = parse_args(argv)
    kind = choose_camera_kind(args.camera_kind, rclpy_importable())
    set_agent_ros(kind)
    if args.config_dir:
        config_dir = Path(args.config_dir)
    else:
        run_dir = args.run_dir or tempfile.mkdtemp(prefix='aiworker_api_')
        config_dir = site.write_site(run_dir, args.scene_port, kind=kind)
    app = build_app(config_dir, args.scene_port)
    print('aiworker_robot API on %s:%d, scene server expected on port %d, configs %s, cameras %s (ROS_DOMAIN_ID=%s)'
          % (args.host, args.port, args.scene_port, config_dir, kind, os.environ.get('ROS_DOMAIN_ID', 'default')), flush=True)
    import uvicorn
    # the caller's address decides who may command: never take it from X-Forwarded-For
    uvicorn.run(app, host=args.host, port=args.port, log_level='info', proxy_headers=False)
    return 0


if __name__ == '__main__':
    sys.exit(main())
