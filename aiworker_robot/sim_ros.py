"""The ROS side of the BG2 sim: robot_body's generic bridge on the scene server's own RobotAPI (job AB, rule R14).

Owner decision (2026-12-08): the sim publishes ROS like the real robot, by default (`ROS=0` turns it off), and the old sim-only
/aiworker/<cam>/image_raw topic is REPLACED. robot_body's `simros` bridge knows no robot: it publishes what profile/ffw_bg2.yaml declares
(`contract` and `cameras`: /joint_states, the compressed colour and wrist depth images, /estop/state) and hands the four controllers'
joint_trajectory messages to a backend. The backend is robot_body's generic `MujocoSimBackend`, built on the SAME RobotAPI the scene
server's HTTP door serves, so there is one e-stop latch (an estop pressed on the HTTP side stops the ROS side too) and one set of
limits: a trajectory goes through `api.command("joints", "move")`, never to the driver. A background scene (MOTION=0) has no `joints`
capability, so a trajectory is refused and nothing moves.

The BG2 has no base and no lidar, so there is no /odom, /scan or /tf. The sim's ROS domain is isolated from the real robot (domain 40 +
slot, loopback, no Zenoh) before rclpy starts. Isaac (BACKEND=issac) keeps its HTTP frames: it has no ROS side here and says so.
"""
from .real.sim_ros_backend import off, start_bridge, stop_sim_ros

try:  # robot_body without the simros adapters (an older checkout): the sim runs without ROS and says so
    from robot_body.simros.adapters import MujocoSimBackend
except ImportError:
    MujocoSimBackend = None

PROFILE = 'ffw_bg2'  # profile/<name>.yaml of the contract this sim publishes
ISAAC = 'issac'  # the BACKEND word of the Isaac scene server (make run SIM=issac)


def make_backend(api, profile, background=True, log=lambda text: None):
    """robot_body's MujocoSimBackend on `api` (the scene server's RobotAPI; None = a backend with no sim). The profile's camera names
    are the scene's own (head_cam, wrist_l_cam, wrist_r_cam, overview), so no camera map is needed; the BG2 has no lidar."""
    if MujocoSimBackend is None:
        raise ImportError('robot_body has no simros adapters')
    return MujocoSimBackend(api, profile=profile, background=background, log=log)


def start_scene_ros(api, backend='mujoco', profile_name=PROFILE, profile_dir=None, env=None, status_file=None,
                    node_factory=None, hooks=None, log=print):
    """Start the bridge on `api` unless ROS is off; returns (status, bridge or None) and never raises.

    `status.line()` is `ROS: on domain N` or `ROS: off (reason)`: printed and, with `status_file`, written there for `make run`."""
    if backend == ISAAC:  # no ROS python in the Isaac venv and no adapter wired for it: the frames stay on HTTP
        return off('Isaac backend: the ROS side is not wired for it', status_file)
    return start_bridge(lambda body: make_backend(api, body, log=log), profile_name, profile_dir, env, status_file,
                        node_factory, hooks, log)


def stop_scene_ros(bridge):
    """Cancel the trajectory the ROS side runs, then release the node; a no-op for None. The API stays the server's to close."""
    if bridge is None:
        return
    close = getattr(bridge.backend, 'close', None)
    if close is not None:  # the adapter's worker thread and its depth renderer
        close()
    stop_sim_ros(bridge)
