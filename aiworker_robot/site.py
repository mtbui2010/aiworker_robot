"""The site folder robot_agent needs, written by robot_body.launch.site: the active location, the dashboard buttons
and configs/locations/<SITE>/connections.json (the four cameras served by the scene server).
Connections the user added stay across starts."""
from pathlib import Path

from robot_body.launch import site as shared

from aiworker_robot import camera_topics

SITE = 'aiworker_sim'  # name of the one site this package runs
CAMERAS = ('head_cam', 'wrist_l_cam', 'wrist_r_cam', 'overview')  # camera names of the MuJoCo scenes (overview = seen from outside)
DEFAULT_SCENE_PORT = 9011  # SCENE_PORT of the humble release (sim/docker/ros/humble.env)
DEFAULTS_DIR = Path(__file__).resolve().parent / 'configs'  # the shipped dashboard buttons
KINDS = shared.KINDS  # ros_topic = live stream of the ROS images the scene server publishes; http = one frame per request
# robot_agent imports this function to turn an Image message into a frame (kcare's connections.json holds the same call as inline
# code, which robot_agent warns is deprecated; the module:function form is the supported one)
DECODE_IMAGE = 'robot_agent.connect.ros.codecs:decode_imgmsg'


def scene_url(port=DEFAULT_SCENE_PORT, host='127.0.0.1'):
    """The scene server's base URL."""
    return 'http://%s:%d' % (host, port)


def camera_connections(scene_port=DEFAULT_SCENE_PORT, host='127.0.0.1', kind='ros_topic', url=None):
    """One camera connection per scene camera; `url` (else host and port) is where http frames are asked."""
    return shared.camera_connections(kind, CAMERAS, url or scene_url(scene_port, host), camera_topics.topic_for,
                                     DECODE_IMAGE)


def write_site(run_dir, scene_port=DEFAULT_SCENE_PORT, host='127.0.0.1', kind='ros_topic', url=None):
    """Write <run_dir>/configs/...; return the config dir to hand to robot_agent."""
    # the cameras are made anew; the shared writer keeps what the user added in the dashboard
    return shared.write_folder(run_dir, SITE, camera_connections(scene_port, host, kind, url), DEFAULTS_DIR)


def read_connections(config_dir):
    """Read back the connections of the site written by write_site."""
    return shared.read_connections(config_dir, SITE)
