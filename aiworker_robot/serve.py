"""Launcher: serve robot_agent's API for aiworker_robot.

    python -m aiworker_robot.serve [--port 8211] [--host 127.0.0.1] [--scene-port 9011]
                                   [--run-dir DIR | --config-dir DIR] [--camera-kind auto|ros_topic|http]

The scene server (sim/scripts/scene_server.py) is what the skills and the camera connections talk to: at
--scene-port, else AIWORKER_SCENE_URL, else port 9011. Without --config-dir the site folder is written under --run-dir.
Cameras: ros_topic = live streams of the images the scene server publishes (needs rclpy in this process: the ROS
release sourced); http = frames polled 5 a second, no ROS. auto (default) = ros_topic when rclpy imports, else http.
The launcher's steps are robot_body.launch.serve's.
"""
import argparse
import os
import sys
from urllib.parse import urlsplit

from robot_body.launch import serve as shared
from robot_body.launch.serve import choose_camera_kind, rclpy_importable, set_agent_ros
from robot_body.skill.hooks import HOOK_TIMEOUT_S

from aiworker_robot import site  # plain package module, imports no robot_agent

DEFAULT_API_PORT = 8211  # sim API port of slot 1, mode mujoco (robot_body ports; the Makefile passes the real value)
URL_VARIABLE = 'AIWORKER_SCENE_URL'  # where the skills find the scene server


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    shared.add_arguments(ap, DEFAULT_API_PORT)
    ap.add_argument('--scene-port', type=int, help='scene server on this host (default: %s, else %d)'
                    % (URL_VARIABLE, site.DEFAULT_SCENE_PORT))
    return ap.parse_args(argv)


def scene_address(scene_port, env=os.environ):
    """The flag, else the environment, else the default; written back for the skills."""
    flag = site.scene_url(scene_port) if scene_port else None
    return shared.service_url(flag, URL_VARIABLE, site.scene_url(), env)


def latch_like_scene_server():
    """A scene server that is still emergency-stopped latches the agent too (also when it comes up later)."""
    from aiworker_robot.skills import _motion_client  # imported late: the skills come with the agent's pack
    client = _motion_client.MotionClient(read_timeout_s=HOOK_TIMEOUT_S)
    shared.latch_like_service(client.health, _motion_client._estop)


def attach_sim_bar(url):
    """Give robot_agent the Sim bar's device agents (aiworker_robot/sim_agent.py); AIWORKER_SIM_BAR=off skips it.
    A Sim bar that cannot be attached never stops the robot's API: it says why and goes on without it."""
    from aiworker_robot import sim_agent
    try:
        from robot_agent.state import current  # imported late, like create_app: after ROBOT_AGENT_ROS is set
        node = sim_agent.attach(current().dm, url)
    except (ImportError, RuntimeError) as err:  # no robot_agent state (a stub app in a test, an agent that did not start)
        print('Sim bar agents not attached: %s' % err, flush=True)
        return
    if node is not None:  # None: attach said why (switch off, or the ROS node is not made yet and will get them)
        print(sim_agent.attached_line(url), flush=True)


def requested_camera_kind(requested, env=os.environ):
    """The camera kind to ask for: the real robot's cameras are ROS topics only, so 'auto' becomes ros_topic there (and a start
    without rclpy stops, instead of falling back to http frames of a scene server that does not exist)."""
    return 'ros_topic' if requested == 'auto' and site.is_real_robot(env) else requested


def main(argv=None):
    args = parse_args(argv)
    kind = choose_camera_kind(requested_camera_kind(args.camera_kind), rclpy_importable())
    set_agent_ros(kind)
    url = scene_address(args.scene_port)
    config_dir = shared.config_dir(args.config_dir, args.run_dir, 'aiworker_api_',
                                   lambda run_dir: site.write_site(run_dir, kind=kind, url=url))
    from robot_agent.app_factory import create_app  # imported late: after ROBOT_AGENT_ROS is set
    app = shared.build_app(create_app, 'aiworker_robot', config_dir, site.site_name())  # sg2_yujin on the real robot
    attach_sim_bar(url)  # the Map tab's Sim bar: POST /agent/sim_command/send
    latch_like_scene_server()  # before the first request is served
    print('aiworker_robot API on %s:%d, scene server expected on port %s, configs %s, cameras %s (ROS_DOMAIN_ID=%s)'
          % (args.host, args.port, urlsplit(url).port, config_dir, kind, os.environ.get('ROS_DOMAIN_ID', 'default')),
          flush=True)
    shared.run_app(app, args.host, args.port)
    return 0


if __name__ == '__main__':
    sys.exit(main())
