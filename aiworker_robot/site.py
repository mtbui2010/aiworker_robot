"""Write and read the site folder robot_agent needs: configs/common/active_location and
configs/locations/<SITE>/connections.json (the four cameras served by the scene server)."""
import json
from pathlib import Path

SITE = 'aiworker_sim'  # name of the one site this package runs
CAMERAS = ('head_cam', 'wrist_l_cam', 'wrist_r_cam', 'overview')  # camera names of the MuJoCo scenes (overview = seen from outside)
DEFAULT_SCENE_PORT = 9011  # SCENE_PORT of the humble release (sim/docker/ros/humble.env)


def camera_connections(scene_port=DEFAULT_SCENE_PORT, host='127.0.0.1'):
    """One http camera connection per scene camera; is_camera makes the dashboard show it."""
    return [{'type': 'http', 'name': name,
             'config': {'url': 'http://%s:%d/camera/%s' % (host, scene_port, name),
                        'method': 'POST', 'is_camera': True, 'timeout': 10}}
            for name in CAMERAS]


def write_site(run_dir, scene_port=DEFAULT_SCENE_PORT, host='127.0.0.1'):
    """Write <run_dir>/configs/...; return the config dir to hand to robot_agent."""
    config_dir = Path(run_dir) / 'configs'
    site_dir = config_dir / 'locations' / SITE
    site_dir.mkdir(parents=True, exist_ok=True)
    (config_dir / 'common').mkdir(parents=True, exist_ok=True)
    (config_dir / 'common' / 'active_location').write_text(SITE + '\n')  # which site folder is live
    (site_dir / 'connections.json').write_text(
        json.dumps(camera_connections(scene_port, host), indent=2) + '\n')
    return config_dir


def read_connections(config_dir):
    """Read back the connections of the site written by write_site."""
    path = Path(config_dir) / 'locations' / SITE / 'connections.json'
    return json.loads(path.read_text())
