"""Launcher: serve robot_agent's API for aiworker_robot without ROS.

    python -m aiworker_robot.serve [--port 8011] [--host 127.0.0.1] [--scene-port 9011]
                                   [--run-dir DIR | --config-dir DIR]

The scene server (sim/scripts/scene_server.py) must run on --scene-port: the skills and the camera
connections talk to it. Without --config-dir the site folder is written under --run-dir.
"""
import argparse
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault('ROBOT_AGENT_ROS', 'off')  # must be set before robot_agent is imported: no ROS on a sim host

from aiworker_robot import site  # noqa: E402  (plain package module, imports no robot_agent)


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--host', default='127.0.0.1')
    ap.add_argument('--port', type=int, default=8011)  # RUN_PORT of the humble release
    ap.add_argument('--scene-port', type=int, default=site.DEFAULT_SCENE_PORT)
    ap.add_argument('--run-dir', default=None, help='where the site folder is written (default: a temp folder)')
    ap.add_argument('--config-dir', default=None, help='use this existing config folder instead of writing one')
    return ap.parse_args(argv)


def build_app(config_dir, scene_port):
    """Create the robot_agent app for this package; the skills read the scene server address from the env."""
    os.environ.setdefault('AIWORKER_SCENE_URL', 'http://127.0.0.1:%d' % scene_port)
    from robot_agent.app_factory import create_app  # imported late: after ROBOT_AGENT_ROS is set
    return create_app('aiworker_robot', config_dir=Path(config_dir), location=site.SITE)


def main(argv=None):
    args = parse_args(argv)
    if args.config_dir:
        config_dir = Path(args.config_dir)
    else:
        run_dir = args.run_dir or tempfile.mkdtemp(prefix='aiworker_api_')
        config_dir = site.write_site(run_dir, args.scene_port)
    app = build_app(config_dir, args.scene_port)
    print('aiworker_robot API on %s:%d, scene server expected on port %d, configs %s'
          % (args.host, args.port, args.scene_port, config_dir), flush=True)
    import uvicorn
    uvicorn.run(app, host=args.host, port=args.port, log_level='info')
    return 0


if __name__ == '__main__':
    sys.exit(main())
