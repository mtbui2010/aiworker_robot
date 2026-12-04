"""The site folder robot_agent needs, written by robot_body.launch.site: the active location, the dashboard buttons
and configs/locations/<SITE>/connections.json (the four cameras served by the scene server).
Connections the user added stay across starts."""
import json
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


def _kept_connections(path):
    """The entries of an existing connections.json that the site did not write; its own are told by their camera name.

    ValueError, the file untouched, when it cannot be read as a list of connections."""
    if not path.exists():
        return []
    try:
        saved = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(saved, list):
            raise ValueError('not a list')
        # an http camera of an earlier version has no agent name: go by the entry's name then
        return [entry for entry in saved
                if ((entry.get('config') or {}).get('agent_name') or entry.get('name')) not in CAMERAS]
    except (OSError, ValueError, AttributeError) as err:  # AttributeError: an entry is no object
        raise ValueError('%s is damaged (%s): it is left as it is; repair it (a copy may be in %s.bak) or move it away'
                         % (path, err, path.name)) from err


def write_site(run_dir, scene_port=DEFAULT_SCENE_PORT, host='127.0.0.1', kind='ros_topic', url=None):
    """Write <run_dir>/configs/...; return the config dir to hand to robot_agent."""
    saved = shared.location_dir(Path(run_dir) / 'configs', SITE) / 'connections.json'
    # the cameras are made anew; what the user added in the dashboard stays (read before the rewrite)
    made = camera_connections(scene_port, host, kind, url) + _kept_connections(saved)
    return shared.write_folder(run_dir, SITE, made, DEFAULTS_DIR)


def read_connections(config_dir):
    """Read back the connections of the site written by write_site."""
    return shared.read_connections(config_dir, SITE)
