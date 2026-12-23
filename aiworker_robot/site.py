"""The site folder robot_agent needs, written by robot_body.launch.site: the active location, the dashboard buttons
and configs/locations/<site>/connections.json. It is this package's own configs/ (tracked in git, robot_body rule R17):
common/ is shared by the real robot and every sim, with ONE button file; a start never writes over a file that is there.
A run dir (tests, dry runs: --run-dir) gets a copy under <run dir>/configs instead. Which site follows the robot and the backend:
  BG2 sim (ROBOT=ffw_bg2)            aiworker_sim  the real-like list without odom and scan (a BG2 has no base) plus the sim-only overview
  SG2 sim (ROBOT=ffw_sg2...)         sg2_sim       the real connection list plus the sim-only overview camera
  real robot (AIWORKER_REAL_ROBOT=1) sg2_yujin     the three real cameras and the read-only state
All three are written from ONE data file, configs/site_connections.yaml (aiworker_robot/site_connections.py); what each sim publishes is
declared in its profile (profile/ffw_bg2.yaml, profile/ffw_sg2.yaml) and tests/test_bg2_ros_contract.py, tests/test_sim_ros_contract.py
keep the two equal.
Config layers (robot_agent docs/common_config.md): the COMMON part (connection list, button seeds, FIND_CONFIGS) is the same for the
sim and the real site; the SITE part (name, ENV, MAP) is each location's own. Connections the user added stay across starts."""
import json
import os
import shutil
from pathlib import Path

from robot_body.launch import site as shared

from aiworker_robot import real_topics, site_connections
from aiworker_robot.configs import real_pack, tasks

SITE = site_connections.location('bg2_sim')['name']  # name of the site the BG2 simulators run (aiworker_sim, unchanged)
BG2_SIM = 'bg2_sim'  # the data file's location of the BG2 sim
SG2_SIM = 'sim'  # the data file's location of the SG2 sim
REAL_SITE = real_topics.location()  # name of the real robot's site (sg2_yujin): a new location, the sim's paths never change
SG2_SIM_SITE = site_connections.location(SG2_SIM)['name']  # name of the SG2 sim's site (sg2_sim): the real list in a sim location
SG2_SIM_ROBOTS = tuple(site_connections.location(SG2_SIM)['robots'])  # the variants (robot.yaml) whose sim runs as SG2_SIM_SITE
ROBOT_VARIABLE = 'ROBOT'  # which variant of robot.yaml runs (the Makefile gives it to the scene server and to the API)
ROBOT_FILE = Path(__file__).resolve().parent.parent / 'robot.yaml'  # holds default_variant
SHADOW_CAMERAS_URL = 'AIWORKER_SHADOW_CAMERAS_URL'  # the shadow's scene service; set = its cameras are served too (default off)
SHADOW_SUFFIX = '_shadow'
CAMERAS = ('head_cam', 'wrist_l_cam', 'wrist_r_cam', 'overview')  # camera names of the MuJoCo scenes (overview = seen from outside)
DEFAULT_SCENE_PORT = 9011  # SCENE_PORT of the humble release (sim/docker/ros/humble.env)
PACKAGE_DIR = Path(__file__).resolve().parent  # given to the launcher: the site folder is PACKAGE_DIR/configs
DEFAULTS_DIR = PACKAGE_DIR / 'configs'  # the site folder at home, and what a run dir is seeded from
BUTTONS_DIR = DEFAULTS_DIR / 'common'  # the ONE button set: buttons.json, button_groups.json
REAL_ROBOT_VARIABLE = real_pack.REAL_ENV  # AIWORKER_REAL_ROBOT, set to 1 by sim/scripts/run_real.sh: the API of the real robot
SCENE_TASK_GROUP = 'task'  # the group of find, pick and place: shipped in scene_task_buttons.json, added to every SIM's buttons
SHARED_GROUPS = ('FIND_CONFIGS', 'ARM_CONFIGS', 'HEAD_CONFIGS', 'LIFT_CONFIGS', 'GRIP_CONFIGS')  # config groups every site shares (the common layer); ENV and MAP are the site's own
EMPTY_FIRST_VERSION = {'ARM_CONFIGS': {'poses': {}}}  # ARM_CONFIGS was first shipped empty: that file holds no edit, so it is refilled
ADDED_LATER_SITE_GROUPS = ('MAP',)  # site groups that older starts did not write: added to a site file that lacks them
KINDS = shared.KINDS  # ros_topic = live stream of the ROS images the scene server publishes; http = one frame per request
# robot_agent imports this function to turn an Image message into a frame (kcare's connections.json holds the same call as inline
# code, which robot_agent warns is deprecated; the module:function form is the supported one)
DECODE_IMAGE = 'robot_agent.connect.ros.codecs:decode_imgmsg'
# the wrist depth topics carry a 16-bit PNG in the plain `compressed` transport, which decode_imgmsg would read as a colour picture:
# this decoder (depth_codecs.py) gives the dashboard the millimetres instead
DECODE_DEPTH = 'aiworker_robot.depth_codecs:decode_depth_compressed'


def scene_url(port=DEFAULT_SCENE_PORT, host='127.0.0.1'):
    """The scene server's base URL."""
    return 'http://%s:%d' % (host, port)


def camera_connections(scene_port=DEFAULT_SCENE_PORT, host='127.0.0.1', kind='ros_topic', url=None):
    """The connections of the BG2 sim: the real-like topics its scene server publishes (colour and wrist depth, joint states, the
    sim-only overview; no odom or scan), or with kind http the four scene cameras polled from `url` (else host and port)."""
    return sim_connections(BG2_SIM, scene_port, host, kind, url)


def is_real_robot(env=os.environ):
    """True for the run of the real robot: sim/scripts/run_real.sh sets AIWORKER_REAL_ROBOT=1 for its API (never a simulator's)."""
    return real_pack.real_mode(env)  # the same reading as the skills (1, true, yes), so the two never disagree


def default_variant(path=ROBOT_FILE):
    """The variant robot.yaml runs when ROBOT is not set (its `default_variant:` line; read as text, the file is large)."""
    for line in Path(path).read_text(encoding='utf-8').splitlines():
        if line.startswith('default_variant:'):  # a top-level key, no indent
            return line.split(':', 1)[1].split('#')[0].strip()
    raise ValueError('%s has no default_variant' % path)


def robot_variant(env=os.environ):
    """The robot variant of this start: ROBOT of the environment, else robot.yaml's default_variant."""
    return env.get(ROBOT_VARIABLE) or default_variant()


def is_sg2_sim(env=os.environ):
    """True for a simulator of the SG2 (a variant listed under the sim location of the data file), the real robot excluded."""
    return not is_real_robot(env) and robot_variant(env) in SG2_SIM_ROBOTS


def site_name(env=os.environ):
    """The location this start runs, by robot and backend: sg2_yujin for the real robot (AIWORKER_REAL_ROBOT=1, always the SG2),
    sg2_sim for the SG2 in the sim, aiworker_sim for the BG2 in the sim."""
    if is_real_robot(env):
        return REAL_SITE
    return SG2_SIM_SITE if is_sg2_sim(env) else SITE


def command_connections(entries):
    """One robot_agent `pub` connection per command entry: a ros_topic the agent is NOT a client of, always with its guard."""
    connections = []
    for name, spec in entries.items():
        entry = shared.ros_connection(name, spec['topic'], spec['interface'], encode_func=spec['encode'], guard=spec['guard'])
        entry['config']['is_client'] = False  # robot_agent then makes a publisher
        connections.append(entry)
    return connections


def ros_connections(entries):
    """One robot_agent ros_topic connection per entry of the data file that the agent subscribes to."""
    connections = []
    for name, spec in entries.items():
        if spec['backend'] != 'ros_topic':  # the only backend the dashboard of the SG2 uses
            raise ValueError('connection %s: backend %r is not supported here (ros_topic)' % (name, spec['backend']))
        more = {'is_camera': True} if spec.get('camera') else {}  # a camera is shown as a picture
        connections.append(shared.ros_connection(name, spec['topic'], spec['interface'], decode_func=spec['decode'], **more))
    return connections


def real_connections():
    """The connections of the real robot: its cameras (compressed topics), its read-only state and vla_bin's two guarded arm
    publishers (guard `vla_arm`: refused unless armed, no jump). All ROS topics (rmw_zenoh to the robot): no scene server, no
    overview camera. Every other move goes through the motion service (its safety layer), never from a connection here."""
    return ros_connections(site_connections.entries_for('real')) + command_connections(site_connections.command_entries())


def sim_connections(location_key, scene_port=DEFAULT_SCENE_PORT, host='127.0.0.1', kind='ros_topic', url=None):
    """The connections of a sim location of the data file: the list of the real robot (minus what the location leaves out) plus the
    sim-only overview camera (same topics, types and decoders; the sim publishes the real topic names). Without ROS (kind http)
    only the cameras exist, polled from the scene server."""
    if kind not in shared.KINDS:  # a misspelt kind must not become one of them
        raise ValueError('camera kind %r: use one of %s' % (kind, ', '.join(shared.KINDS)))
    entries = site_connections.entries_for(location_key)
    if kind == 'ros_topic':
        return ros_connections(entries)
    service_url = url or scene_url(scene_port, host)
    # a depth tile has no frame to poll: the scene server hands depth out only through /rgbd, so only colour cameras are polled
    return [shared.http_camera(name, service_url) for name, spec in entries.items()
            if spec.get('camera') and not spec.get('depth')]


def sg2_sim_connections(scene_port=DEFAULT_SCENE_PORT, host='127.0.0.1', kind='ros_topic', url=None):
    """The connections of the SG2 sim: the very list of the real robot plus the sim-only overview camera."""
    return sim_connections(SG2_SIM, scene_port, host, kind, url)


def shadow_camera_connections(env=os.environ, kind='http'):
    """With AIWORKER_SHADOW_CAMERAS_URL (the shadow's scene service) set and kind http: the same cameras polled from the shadow,
    named <camera>_shadow, so one dashboard shows the real cameras first and the shadow's after them. Unset: nothing."""
    url = env.get(SHADOW_CAMERAS_URL)
    if not url or kind != 'http':
        return []
    shadow = []
    for entry in (shared.http_camera(name, url.rstrip('/')) for name in CAMERAS):
        entry['name'] = entry['config']['agent_name'] = entry['name'] + SHADOW_SUFFIX  # the URL keeps the plain camera name
        shadow.append(entry)
    return shadow


def connections_for(env=os.environ, scene_port=DEFAULT_SCENE_PORT, host='127.0.0.1', kind='ros_topic', url=None):
    """The connections this start writes: the real list, the SG2 sim's, or the BG2 sim's (plus the shadow's cameras, if asked)."""
    if is_real_robot(env):  # the real robot ignores the scene server and the camera kind
        return real_connections()
    if is_sg2_sim(env):
        return sg2_sim_connections(scene_port, host, kind, url) + shadow_camera_connections(env, kind)
    return camera_connections(scene_port, host, kind, url) + shadow_camera_connections(env, kind)


def scene_task_seed():
    """The scene tasks (find, pick, place) of scene_task_buttons.json: (buttons, groups)."""
    shipped = json.loads((DEFAULTS_DIR / 'scene_task_buttons.json').read_text())
    return shipped['buttons'], shipped['groups']


def seed_real_buttons(run_dir, scene_tasks=False):
    """The dashboard of every site starts from ONE button set, the real robot's (buttons.json, button_groups.json: motion buttons
    plus the safety and base groups). `scene_tasks` (any sim) adds the group `task`: find cube, pick cube, place left spot
    (scene_task_buttons.json); the real robot's set has none.
    Written where no file is, and refreshed where the file is still the copy this code wrote (see write_shipped_copy); a file
    the user edited stays."""
    common = Path(run_dir) / 'configs' / 'common'
    common.mkdir(parents=True, exist_ok=True)
    for name in shared.BUTTON_FILES:
        # robot_body's rule R16: the real robot's set, plus the scene tasks for a sim; the copy follows the shipped file while unedited
        shared.write_shipped_copy(common / name, shared.shipped_buttons(BUTTONS_DIR, name, scene_task_seed() if scene_tasks else None))
    if not scene_tasks:
        add_missing_real_groups(common)
    shorten_shipped_group_names(common)


# The names these groups were shipped with before they were shortened (the long explanation was the name): id -> (old name, short name).
SHORTENED_GROUP_NAMES = {
    'safety': ('Safety: use Physical AI Manager or this UI, one at a time, never both', 'Safety · Physical AI Manager or this UI, one at a time'),
    'base': ('Base: small steps at 0.1 m/s and 0.2 rad/s, Arm first, stops 0.4 m before an obstacle', 'Base · Arm first'),
}


def shorten_shipped_group_names(common):
    """A button file from an earlier run holds the old long names: give the short name only where the name is still exactly the old
    shipped text (an edited name stays), and touch nothing else."""
    groups_file = common / 'button_groups.json'
    groups = json.loads(groups_file.read_text())
    changed = False
    for group in groups:
        old, short = SHORTENED_GROUP_NAMES.get(group['id'], (None, None))
        if old is not None and group['name'] == old:
            group['name'], changed = short, True
    if changed:
        groups_file.write_text(json.dumps(groups, indent=2) + '\n')


def add_missing_real_groups(common):
    """A button file from an earlier run lacks the groups shipped since (e.g. `base`): add each missing group, in its shipped place, with
    its buttons. Nothing else is touched: a renamed group, a button the user added or deleted, the order stay as they are."""
    groups_file, buttons_file = common / 'button_groups.json', common / 'buttons.json'
    shipped_groups = json.loads((BUTTONS_DIR / 'button_groups.json').read_text())
    groups, buttons = json.loads(groups_file.read_text()), json.loads(buttons_file.read_text())
    have = {g['id'] for g in groups}
    added = []
    for i, group in enumerate(shipped_groups):
        if group['id'] in have:
            continue
        before = next((g['id'] for g in reversed(shipped_groups[:i]) if g['id'] in have), None)  # the nearest shipped group already before it
        at = next((j + 1 for j, g in enumerate(groups) if g['id'] == before), 0)
        groups.insert(at, group)
        have.add(group['id'])
        added.append(group['id'])
    if not added:
        return
    shipped_buttons = json.loads((BUTTONS_DIR / 'buttons.json').read_text())
    # a button already in the file (its group was lost from the group file, not its buttons) must not be added again
    present = {b['id'] for b in buttons}
    buttons += [b for b in shipped_buttons if b['group'] in added and b['id'] not in present]
    groups_file.write_text(json.dumps(groups, indent=2) + '\n')
    buttons_file.write_text(json.dumps(buttons, indent=2) + '\n')


def write_site(run_dir, scene_port=DEFAULT_SCENE_PORT, host='127.0.0.1', kind='ros_topic', url=None, env=os.environ):
    """Write <run_dir>/configs/...; return the config dir to hand to robot_agent. run_dir = PACKAGE_DIR: the tracked files."""
    name = site_name(env)
    home = shared.is_home(Path(run_dir) / 'configs', DEFAULTS_DIR)
    # ONE button set for every site (the real robot's); only a sim link has a scene to find, pick and place in, so only a sim
    # site gets the group `task` on top. Seeded before the shared writer, which only copies a button file where none is there.
    if not home:  # at home the button files are the set itself: nothing to seed, nothing added for a sim
        seed_real_buttons(run_dir, scene_tasks=name != REAL_SITE)
    # the connections are made anew; the shared writer keeps what the user added in the dashboard. `own` = every name of the data
    # file, so an entry of another kind (a state topic after a switch to http) is dropped and never left over
    ours = connections_for(env, scene_port, host, kind, url)
    own = [*site_connections.all_names(), *(camera + SHADOW_SUFFIX for camera in CAMERAS)]  # a shadow camera is ours too
    config_dir = shared.write_folder(run_dir, name, ours, DEFAULTS_DIR, own=own,
                                     extra_buttons=scene_task_seed() if name != REAL_SITE else None)  # R16: a sim adds its scene tasks
    write_common_layer(config_dir)  # COMMON part: the groups every site shares (once; a file there holds the user's edits)
    add_missing_skills(config_dir)  # the run folder's skill registry gets the skills of the shared table it lacks
    write_site_layer(config_dir, name)  # SITE part: the groups of this location only (ENV, MAP)
    write_map_files(config_dir, name)  # the Map tab's picture
    return config_dir


def write_map_files(config_dir, name=SITE):
    """Copy the shipped Map picture(s) (configs/map/, drawn by sim/scripts/render_topdown.py) into <site>/map/, where robot_agent
    serves site files. Written at every start: the picture is generated from the scene, not edited by a user."""
    target = shared.location_dir(config_dir, name) / 'map'
    target.mkdir(parents=True, exist_ok=True)
    for picture in sorted((DEFAULTS_DIR / 'map').glob('*.png')):
        shutil.copyfile(picture, target / picture.name)


def write_layers(config_dir, name=SITE):
    """Create the common groups file and the site's own file when absent (a file already there holds the user's edits)."""
    write_common_layer(config_dir)
    write_site_layer(config_dir, name)


def arm_poses_to_lists(group):
    """Rewrite, in place, every pose of an ARM_CONFIGS group that names all 7 joints of an arm one by one into the
    'left' / 'right' list form (degrees, joint1..joint7); other keys stay. True when something changed."""
    changed = False
    poses = group.get('poses') if isinstance(group, dict) else None
    for entry in (poses.values() if isinstance(poses, dict) else []):
        if not isinstance(entry, dict):
            continue
        for key, prefix in (('left', 'arm_l_joint'), ('right', 'arm_r_joint')):
            names = ['%s%d' % (prefix, i + 1) for i in range(7)]
            if key not in entry and all(name in entry for name in names):
                entry[key] = [entry.pop(name) for name in names]
                changed = True
    return changed


def add_missing_skills(config_dir):
    """The run folder's skill registry gets the skills of the shared table it lacks (robot_body's rule R16, `add_missing_skills`)."""
    from aiworker_robot.configs import skills_config  # noqa: PLC0415  (loaded only here: it imports the real and nav packs)
    return shared.add_missing_skills(config_dir, skills_config.SKILL_CONFIGS)


def write_common_layer(config_dir):
    """The COMMON part: the groups every site of the robot shares, written once from the values of tasks.py."""
    common_file = Path(config_dir) / 'common' / tasks.CONFIG_LAYERS['common_file']
    shared_groups = {name: getattr(tasks, name) for name in SHARED_GROUPS}
    shipped_text = json.dumps(shared_groups, indent=2) + '\n'
    if not common_file.exists():
        shared.write_shipped_copy(common_file, shipped_text)  # first write: also records the copy, so a later start can refresh it
        return
    shared.write_shipped_copy(common_file, shipped_text)  # refreshed only while the file is still the recorded copy; else it holds edits
    try:  # a file written before a group existed: add that group, touch nothing else
        saved = json.loads(common_file.read_text())
        if not isinstance(saved, dict):
            raise ValueError('not a JSON object')
    except (OSError, ValueError) as err:  # never overwrite what we cannot read: it may hold the user's edits
        print('Common file %s not read (%s): no group added' % (common_file, err))
        return
    # a group that is absent, or still the empty first version of ARM_CONFIGS (nothing of the user's in it), gets the shipped value
    # (a robot whose shipped value is itself empty has nothing to refill: it would rewrite the file and print on every start)
    missing = [name for name in SHARED_GROUPS if name not in saved
               or (saved[name] == EMPTY_FIRST_VERSION.get(name) and getattr(tasks, name) != saved[name])]
    if 'ARM_CONFIGS' not in missing and arm_poses_to_lists(saved.get('ARM_CONFIGS')):  # per-joint poses of the 2nd version
        common_file.write_text(json.dumps(saved, indent=2) + '\n')  # the user's own values, now as left/right lists
        print('Common file %s: ARM_CONFIGS poses rewritten as left/right lists' % common_file)
    if missing:
        saved.update({name: getattr(tasks, name) for name in missing})
        common_file.write_text(json.dumps(saved, indent=2) + '\n')
        print('Common file %s: added the %s group' % (common_file, ', '.join(missing)))


def write_site_layer(config_dir, name=SITE):
    """The SITE part of location `name`: its own groups (ENV, MAP), written when absent."""
    site_file = shared.location_dir(config_dir, name) / 'skill_configs_override.json'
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


def read_connections(config_dir, name=SITE):
    """Read back the connections of the site (default: the sim's) written by write_site."""
    return shared.read_connections(config_dir, name)
