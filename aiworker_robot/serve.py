"""Launcher: serve robot_agent's API for aiworker_robot.

    python -m aiworker_robot.serve [--port 21021] [--host 127.0.0.1] [--scene-port 22021]
                                   [--run-dir DIR | --config-dir DIR] [--camera-kind auto|ros_topic|http]

On the real robot (AIWORKER_MOTION=inproc, its default there) the motion service and its safety layer run INSIDE this
process (aiworker_robot/real/inproc.py); with AIWORKER_MOTION=http, and in the sim, it is a server of its own.
The scene server (sim/scripts/scene_server.py) is what the skills and the camera connections talk to: at
--scene-port, else AIWORKER_SCENE_URL, else port 22021. The site folder is this package's own configs/ (tracked); with
--run-dir it is written under that folder instead (tests, dry runs), with --config-dir it is used as it is.
Cameras: ros_topic = live streams of the images the scene server publishes (needs rclpy in this process: the ROS
release sourced); http = frames polled 5 a second, no ROS. auto (default) = ros_topic when rclpy imports, else http.
The launcher's steps are robot_body.launch.serve's.
"""
import argparse
import os
import socket
import sys
from urllib.parse import urlsplit

from robot_body.launch import serve as shared
from robot_body.launch.serve import choose_camera_kind, rclpy_importable, set_agent_ros
from robot_body.skill.hooks import HOOK_TIMEOUT_S

from aiworker_robot import guards, site  # plain package module, imports no robot_agent

DEFAULT_API_PORT = 21021  # sim API port of slot 1, mode mujoco (robot_body ports; the Makefile passes the real value)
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
    client = _motion_client.make_client(read_timeout_s=HOOK_TIMEOUT_S)

    def health():
        body = client.health()  # the real service names its latch `estop`, the sim's scene server `estopped`
        return dict(body, estopped=body.get('estopped', body.get('estop', False)))
    shared.latch_like_service(health, _motion_client._estop)


def start_motion():
    """The motion service inside this process (AIWORKER_MOTION=inproc), else None; SystemExit when it cannot start."""
    from aiworker_robot.real import inproc  # imported late: robot_body's service comes with it
    try:
        if inproc.motion_mode() == 'http':
            return None
        motion = inproc.start()
    except (ValueError, OSError, RuntimeError, ImportError) as err:
        raise SystemExit('FAILED motion service in the API process: %s' % err) from err
    from aiworker_robot.skills import _motion_client
    _motion_client.use_dispatch(motion.dispatch)  # the skills, the hooks and the latch now call it directly
    print('motion service in this process (no port), DISARMED: arm it with robot_arm', flush=True)
    return motion


def disarm_on_exit(motion):
    """On SIGTERM / Ctrl-C disarm first (goals cancelled, base halted): uvicorn would wait for a running move."""
    import uvicorn
    original = uvicorn.Server.handle_exit

    def handle_exit(server, sig, frame):
        motion.stop_now().join(2.0)  # the cancel must be out before the process goes
        original(server, sig, frame)
    uvicorn.Server.handle_exit = handle_exit


EXIT_WAIT_S = 2  # how long a stopping server waits for open connections (the dashboard keeps its camera sockets open)


def close_connections_on_exit():
    """On SIGTERM / Ctrl-C uvicorn waits for open connections without a limit; give them EXIT_WAIT_S."""
    import uvicorn
    original = uvicorn.Server.handle_exit

    def handle_exit(server, sig, frame):
        server.config.timeout_graceful_shutdown = EXIT_WAIT_S
        original(server, sig, frame)
    uvicorn.Server.handle_exit = handle_exit


def add_safety_route(app, motion):
    """GET /motion/safety (read only): what `run_real.sh status` shows when there is no service port."""
    from fastapi.routing import APIRoute
    route = APIRoute('/motion/safety', motion.api.safety, methods=['GET'])
    app.router.routes.insert(0, route)  # first: a static mount of the app must not shadow it


def attach_safe_motion():
    """node.agents['safe_motion'] for the skills; without it they make a client themselves, so a failure only says why."""
    from aiworker_robot import motion_attach
    from aiworker_robot.skills import _motion_client
    try:
        from robot_agent.state import current
        motion_attach.attach(current().dm, _motion_client.make_client())
    except (ImportError, RuntimeError, AttributeError) as err:
        print('safe_motion agent not attached: %s' % err, flush=True)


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


def separate_sim_runtime(env=os.environ):
    """A sim writes its runtime state (world belief, run records, logs, heartbeat) under its own host name, so that it never
    reads or overwrites the real robot's in the shared configs/common (robot_agent names these files by ROBOT_AGENT_HOST)."""
    if not site.is_real_robot(env):
        env.setdefault('ROBOT_AGENT_HOST', '%s-%s' % (socket.gethostname(), site.site_name(env)))


def main(argv=None):
    args = parse_args(argv)
    if not (args.config_dir or args.run_dir):  # the shared folder of the package
        separate_sim_runtime()
    kind = choose_camera_kind(requested_camera_kind(args.camera_kind), rclpy_importable())
    set_agent_ros(kind)
    url = scene_address(args.scene_port)
    config_dir = shared.config_dir(args.config_dir, args.run_dir, 'aiworker_api_',
                                   lambda run_dir: site.write_site(run_dir, kind=kind, url=url),
                                   package_dir=site.PACKAGE_DIR)
    motion = start_motion()  # before robot_agent: the link initialises rclpy first
    try:
        guards.register()  # before robot_agent makes any connection
        from robot_agent.app_factory import create_app  # imported late: after ROBOT_AGENT_ROS is set
        app = shared.build_app(create_app, 'aiworker_robot', config_dir, site.site_name())  # sg2_yujin on the real robot
        attach_sim_bar(url)  # the Map tab's Sim bar: POST /agent/sim_command/send
        attach_safe_motion()  # after the Sim bar: its stand-in node takes the agent too
        latch_like_scene_server()  # before the first request is served
        if motion:
            add_safety_route(app, motion)
            disarm_on_exit(motion)
        close_connections_on_exit()
        where = 'motion in process' if motion else 'scene server expected on port %s' % urlsplit(url).port
        print('aiworker_robot API on %s:%d, %s, configs %s, cameras %s (ROS_DOMAIN_ID=%s)'
              % (args.host, args.port, where, config_dir, kind, os.environ.get('ROS_DOMAIN_ID', 'default')), flush=True)
        shared.run_app(app, args.host, args.port)
    finally:
        if motion:
            motion.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
