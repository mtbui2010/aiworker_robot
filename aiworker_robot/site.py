"""The site folder robot_agent needs, written by robot_body.launch.site: the active location, the dashboard buttons
and configs/locations/<SITE>/connections.json (the four cameras served by the scene server).
Connections the user added stay across starts."""
import json
import os
import shutil
from pathlib import Path

from robot_body.launch import site as shared

from aiworker_robot import camera_topics
from aiworker_robot.configs import real_pack, tasks

SITE = 'aiworker_sim'  # name of the one site this package runs
CAMERAS = ('head_cam', 'wrist_l_cam', 'wrist_r_cam', 'overview')  # camera names of the MuJoCo scenes (overview = seen from outside)
DEFAULT_SCENE_PORT = 9011  # SCENE_PORT of the humble release (sim/docker/ros/humble.env)
DEFAULTS_DIR = Path(__file__).resolve().parent / 'configs'  # the shipped dashboard buttons
REAL_ROBOT_VARIABLE = real_pack.REAL_ENV  # AIWORKER_REAL_ROBOT, set to 1 by sim/scripts/run_real.sh: the API of the real robot
REAL_BUTTON_FILES = {'buttons.json': 'buttons_real.json', 'button_groups.json': 'button_groups_real.json'}  # shipped for it
SHARED_GROUPS =('FIND_CONFIGS',)  # config groups every site shares (the common layer); ENV and MAP are the site's own
ADDED_LATER_SITE_GROUPS = ('MAP',)  # site groups that older starts did not write: added to a site file that lacks them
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


def is_real_robot(env=os.environ):
    """True for the run of the real robot: sim/scripts/run_real.sh sets AIWORKER_REAL_ROBOT=1 for its API (never a simulator's)."""
    return real_pack.real_mode(env)  # the same reading as the skills (1, true, yes), so the two never disagree


def seed_real_buttons(run_dir):
    """The real robot's dashboard starts from its own buttons (the sim's motion buttons plus the safety group, no scene tasks).
    Written only where the shared writer would write the sim's: a file already there holds the user's edits."""
    common = Path(run_dir) / 'configs' / 'common'
    common.mkdir(parents=True, exist_ok=True)
    for name in shared.BUTTON_FILES:
        target = common / name
        if not target.exists():
            target.write_text((DEFAULTS_DIR / REAL_BUTTON_FILES[name]).read_text())


def write_site(run_dir, scene_port=DEFAULT_SCENE_PORT, host='127.0.0.1', kind='ros_topic', url=None, env=os.environ):
    """Write <run_dir>/configs/...; return the config dir to hand to robot_agent."""
    if is_real_robot(env):  # before the shared writer, which only adds the sim's buttons where none are
        seed_real_buttons(run_dir)
    # the cameras are made anew; the shared writer keeps what the user added in the dashboard
    config_dir = shared.write_folder(run_dir, SITE, camera_connections(scene_port, host, kind, url), DEFAULTS_DIR)
    write_layers(config_dir)  # the common file and the site file of the config layers
    write_map_files(config_dir)  # the Map tab's picture
    return config_dir


def write_map_files(config_dir):
    """Copy the shipped Map picture(s) (configs/map/, drawn by sim/scripts/render_topdown.py) into <site>/map/, where robot_agent
    serves site files. Written at every start: the picture is generated from the scene, not edited by a user."""
    target = shared.location_dir(config_dir, SITE) / 'map'
    target.mkdir(parents=True, exist_ok=True)
    for picture in sorted((DEFAULTS_DIR / 'map').glob('*.png')):
        shutil.copyfile(picture, target / picture.name)


def write_layers(config_dir):
    """Create the common groups file and the site's own file when absent (a file already there holds the user's edits)."""
    common_file = Path(config_dir) / 'common' / tasks.CONFIG_LAYERS['common_file']
    if not common_file.exists():  # every site shares these groups: the values of tasks.py
        shared_groups = {name: getattr(tasks, name) for name in SHARED_GROUPS}
        common_file.write_text(json.dumps(shared_groups, indent=2) + '\n')
    site_file = shared.location_dir(config_dir, SITE) / 'skill_configs_override.json'
    if not site_file.exists():  # the site-only groups (ENV, MAP); later, only the keys that differ from common
        site_groups = {name: getattr(tasks, name) for name in tasks.CONFIG_LAYERS['required']}
        site_file.write_text(json.dumps(site_groups, indent=2) + '\n')
    else:
        add_missing_site_groups(site_file)


def add_missing_site_groups(site_file):
    """One-time, additive: a site file written before MAP existed gets the shipped MAP. Every other key stays as it is, a MAP
    that is there is never touched (so a second start does nothing), and a file that cannot be read is left alone."""
    try:
        saved = json.loads(site_file.read_text())
        if not isinstance(saved, dict):
            raise ValueError('not a JSON object')
    except (OSError, ValueError) as err:  # never overwrite what we cannot read: it may hold the user's edits
        print('Site file %s not read (%s): MAP not added, the Map tab stays hidden until it is fixed' % (site_file, err))
        return
    missing = [name for name in ADDED_LATER_SITE_GROUPS if name not in saved]
    if not missing:
        return
    saved.update({name: getattr(tasks, name) for name in missing})  # key level: nothing else changes
    temporary = site_file.with_name(site_file.name + '.tmp')  # write whole, then swap: no half file if we stop here
    temporary.write_text(json.dumps(saved, indent=2) + '\n')
    temporary.replace(site_file)
    print('Site file %s: added the %s group (the Map tab and its Sim bar)' % (site_file, ', '.join(missing)))


def read_connections(config_dir):
    """Read back the connections of the site written by write_site."""
    return shared.read_connections(config_dir, SITE)
