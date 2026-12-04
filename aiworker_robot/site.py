"""Write and read the site folder robot_agent needs: configs/common/active_location and
configs/locations/<SITE>/connections.json (the four cameras served by the scene server).
Connections the user added stay across starts."""
import json
from pathlib import Path

from aiworker_robot import camera_topics

SITE = 'aiworker_sim'  # name of the one site this package runs
CAMERAS = ('head_cam', 'wrist_l_cam', 'wrist_r_cam', 'overview')  # camera names of the MuJoCo scenes (overview = seen from outside)
DEFAULT_SCENE_PORT = 9011  # SCENE_PORT of the humble release (sim/docker/ros/humble.env)
DEFAULTS_DIR = Path(__file__).resolve().parent / 'configs'  # the shipped dashboard buttons
BUTTON_FILES = ('buttons.json', 'button_groups.json')  # robot_agent reads both from configs/common
KINDS = ('ros_topic', 'http')  # ros_topic = live stream of the ROS images the scene server publishes; http = one frame per request
# robot_agent imports this function to turn an Image message into a frame (kcare's connections.json holds the same call as inline
# code, which robot_agent warns is deprecated; the module:function form is the supported one)
DECODE_IMAGE = 'robot_agent.connect.ros.codecs:decode_imgmsg'


def _ros_topic_camera(name):
    """A live camera: robot_agent subscribes to the scene server's image topic of this camera."""
    return {'type': 'ros_topic', 'name': name,
            'config': {'conn_name': camera_topics.topic_for(name), 'conn_type': 'ros_topic', 'is_client': True,
                       'agent_name': name, 'data_interface': 'sensor_msgs/msg/Image', 'is_camera': True,
                       'decode_func': DECODE_IMAGE}}


def _http_camera(name, scene_port, host):
    """A camera without ROS: robot_agent POSTs to the scene server for a frame, 5 a second while somebody watches."""
    return {'type': 'http', 'name': name,
            'config': {'url': 'http://%s:%d/camera/%s' % (host, scene_port, name), 'agent_name': name,
                       'method': 'POST', 'is_camera': True, 'timeout': 10, 'stream_hz': 5}}


def camera_connections(scene_port=DEFAULT_SCENE_PORT, host='127.0.0.1', kind='ros_topic'):
    """One camera connection per scene camera; is_camera makes the dashboard show it. kind: see KINDS."""
    if kind not in KINDS:
        raise ValueError('camera kind %r: use one of %s' % (kind, ', '.join(KINDS)))
    if kind == 'http':
        return [_http_camera(name, scene_port, host) for name in CAMERAS]
    return [_ros_topic_camera(name) for name in CAMERAS]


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


def write_site(run_dir, scene_port=DEFAULT_SCENE_PORT, host='127.0.0.1', kind='ros_topic'):
    """Write <run_dir>/configs/...; return the config dir to hand to robot_agent."""
    config_dir = Path(run_dir) / 'configs'
    site_dir = config_dir / 'locations' / SITE
    site_dir.mkdir(parents=True, exist_ok=True)
    (config_dir / 'common').mkdir(parents=True, exist_ok=True)
    (config_dir / 'common' / 'active_location').write_text(SITE + '\n')  # which site folder is live
    path = site_dir / 'connections.json'
    # the cameras are made anew; the connections the user added in the dashboard (AI servers ...) stay
    made = camera_connections(scene_port, host, kind) + _kept_connections(path)
    path.write_text(json.dumps(made, indent=2) + '\n')
    _add_default_buttons(config_dir / 'common')
    return config_dir


def _add_default_buttons(common_dir):
    """Copy the shipped dashboard buttons; a file already there holds the user's edits and is kept."""
    for name in BUTTON_FILES:
        target = common_dir / name
        if not target.exists():
            target.write_text((DEFAULTS_DIR / name).read_text())


def read_connections(config_dir):
    """Read back the connections of the site written by write_site."""
    path = Path(config_dir) / 'locations' / SITE / 'connections.json'
    return json.loads(path.read_text())
