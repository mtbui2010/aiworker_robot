"""The AI Worker's config groups read by robot_agent (a site's edit in Global Configs replaces a whole group).

Plain data: it loads without robot_agent (its one import, os, is for the real robot's switch AIWORKER_REAL_ROBOT: AI cards).
With CONFIG_LAYERS on, a group is the common layer (configs/common/skill_configs.json, written from the values below at
the first start) with the site's keys merged per key; `required` groups are site-only (robot_agent docs/common_config.md).
"""
import os  # the process environment: the switch of the real robot
from pathlib import Path

from robot_body import data_dirs  # where recordings live

# The common config layer switch: ENV (the scene's places) and MAP (the Map tab: its picture and pixel frame live in the site
# folder) are site-only, as in kcare; the other groups are shared by every site. A site-only group has to be IN the site's file to
# be listed by GET /skill-configs (aiworker_robot/site.py writes it there), else only GET /skill-configs/MAP finds it.
CONFIG_LAYERS = {'merge': True, 'required': ['ENV', 'MAP'], 'common_file': 'skill_configs.json'}

# The AI server cards of this robot (robot_agent docs/ai_cards.md): created at a location that does not have them; the
# user then edits the lines in the dashboard. All on this machine. `find` looks with the camera and the `detector`
# card; delete the card and find, pick and place answer "not configured".
# assumed: the owner's choice of models for this robot; the ports are the servers' usual ones
AI_CARDS_ALL = {
    # the mandatory card of every robot (once `llm`); the old id still resolves through the alias
    'vlm': {'kind': 'vlms', 'aliases': ['llm'],
            'servers': [{'provider': 'ollama', 'url': 'http://127.0.0.1:11434', 'model': 'qwen3-vl:8b-instruct'}]},
    'stt': {'kind': 'voices', 'servers': [{'url': 'http://127.0.0.1:8000',
                                           'model': 'deepdml/faster-whisper-large-v3-turbo-ct2'}]},
    # open vocabulary words
    'detector': {'kind': 'visions', 'skills': ['find', 'pick'],
                 'servers': [{'url': 'http://127.0.0.1:11435', 'model': 'grounded-sam'}]},
    # the vlaserve that serves the fine-tuned pi0.5 policy of the vla_bin skill (docs/vla_bin.md); on the real robot too
    'vla_bin': {'kind': 'vlas', 'servers': [{'url': 'http://127.0.0.1:11450', 'model': 'sg2-bin'}]},
}


def ai_cards_for(env):
    """The AI cards of this start: every card of AI_CARDS_ALL, the same for the real robot and every sim (`env` is kept so that
    callers need no change). A card whose server is not running shows as not reachable; it does not hide the skill."""
    return dict(AI_CARDS_ALL)


AI_CARDS = ai_cards_for(os.environ)  # what robot_agent reads: it imports this module in the API process, where the switch is set

# The named places of the workbench scene (workbench_pick_place), the destinations of "put the cube on the green mat"
# (robot_agent docs/env.md). The robot has no base: `loc` is where it stands, always the origin (docs/scenes.md), and
# `point` is the spot in the base frame: x, y on the surface and z = the height of that surface; `place` stands the held
# object on it. Each entry says where its numbers come from: `source` (file:line) or `assumed: True`. `reach` says which
# hand can put something down there (an offline kinematic check, docs/pick_place.md "Named places"); the items start on
# the left side, so pick takes them with the left hand. No `search: False` on purpose: with it the planner, which has
# just looked at the items (a stale `found`), left the Find and Pick of the first item out (2 runs, 3 probes; PILOT.md).
_STANDS_AT_ORIGIN = {'x': 0.0, 'y': 0.0, 'rz': 0}
ENV = {
    'green mat': {
        'aliases': ['mat', 'target mat'],
        'loc': dict(_STANDS_AT_ORIGIN), 'surface': True,
        'point': {'x': 0.8, 'y': -0.25, 'z': 0.722},
        'source': 'sim/scenes/workbench_pick_place.xml:19 (target_mat pos 0.8 -0.25 0.721, half height 0.001: top 0.722)',
        'reach': 'right hand only (offline check, pitch 75 deg); the left hand, which takes the items, cannot reach it',
    },
    'left bench spot': {
        'aliases': ['left spot'],
        'loc': dict(_STANDS_AT_ORIGIN), 'surface': True,
        'point': {'x': 0.68, 'y': 0.32, 'z': 0.72},
        'source': ('x, y: configs/buttons.json:48 (button place_left, 0.68 0.32, chosen by hand beside the cube start, '
                   'not measured again); z: bench top, sim/scenes/workbench_pick_place.xml:10-11 (0.70 + 0.02)'),
        'reach': 'left hand (offline check, pitches 45 60 75 deg)',
    },
    'centre bench spot': {
        'aliases': ['centre spot', 'middle bench spot'],
        'loc': dict(_STANDS_AT_ORIGIN), 'surface': True,
        'point': {'x': 0.62, 'y': 0.05, 'z': 0.72},  # y > 0: pick takes an item here with the left hand (side_of)
        'assumed': True,  # x, y chosen by us near the middle, 0.13 m from the nearest item; z: bench top (scene :10-11)
        'reach': 'both hands (offline check, pitches 30 45 60 75 deg)',
    },
}

# The Map tab of the workbench scene (docs/sim_bar.md): a picture from above, the places drawn on it and the Sim bar. The
# scene this MAP is for (ENV above too): the Sim bar's `state` lists the places only for it.
ENV_SCENE = 'workbench_pick_place'
SIM_AGENT, POSE_AGENT = 'sim_command', 'sim_pose'  # device agents of aiworker_robot/sim_agent.py (robot_agent POST /agent/<name>/send)
MAP_MARGIN_M = 0.10  # floor shown around the bench top; assumed: our choice, only for a look
_SCENE_FILE = 'sim/scenes/workbench_pick_place.xml'
_MARK_M = 0.08  # side of the square that marks a named spot of the bench; assumed: a marker, not a size of anything


def _place_surface(name, size, size_source=None):
    """The Map tab's surface of the ENV place `name`: its point (with its source or assumed mark) and a square of `size` m."""
    point = ENV[name]['point']
    surface = {'name': name, 'centre': [point['x'], point['y']], 'size': size, 'yaw_deg': 0, 'height': point['z']}
    surface.update({'source': ENV[name]['source']} if 'source' in ENV[name] else {'assumed': True})  # the point's
    surface.update({'size_source': size_source} if size_source else {'size_assumed': True})  # and the size's own
    return surface


# Picture and frame follow aiworker_robot/map_frame.py: bench top 0.70 x 1.30 m at (0.83, 0) plus MAP_MARGIN_M each side, 0.004 m
# a pixel (assumed, our choice). The picture is made by sim/scripts/render_topdown.py (a camera looking straight down, robot and
# items hidden: the items are drawn live from the Sim bar's `state`). The robot has no base, so there is no `goal`: the map is
# for looking.
MAP = {
    'image': {
        'file': 'map/topdown.png',
        'frame': {'resolution': 0.004, 'origin': [0.38, -0.75], 'width': 225, 'height': 375},
        'source': _SCENE_FILE + ':10-11 (bench top: centre 0.83 0, half 0.35 0.65), margin MAP_MARGIN_M, resolution assumed',
    },
    'surfaces': [
        {'name': 'workbench', 'centre': [0.83, 0.0], 'size': [0.70, 1.30], 'yaw_deg': 0, 'height': 0.72,
         'source': _SCENE_FILE + ':10-11 (body pos 0.83 0 0.70, bench_top half 0.35 0.65 0.02)'},
        _place_surface('green mat', [0.18, 0.18], _SCENE_FILE + ':19 (target_mat half 0.09 0.09)'),
        _place_surface('left bench spot', [_MARK_M, _MARK_M]),
        _place_surface('centre bench spot', [_MARK_M, _MARK_M]),
    ],
    # the robot, from the scene server's model (a read-only agent: polling it never clears a pending Stop)
    'pose': {'agent': POSE_AGENT, 'x': 'pose.position.x', 'y': 'pose.position.y', 'orientation': 'pose.orientation',
             'period_s': 0.5},
    'confirm_goal': False,
    'sim': {'agent': SIM_AGENT},  # the Sim bar: `state`, `reset` (aiworker_robot/sim_command.py)
}

# The teleop functions the dashboard lists (robot_agent core/teleop.py): the `leader` node of robot_teleop watches the leader arms
# and publishes /teleop/leader/state; `leader_follow` is the node that makes the follower arms copy them while a pedal / voice / Start
# trigger says go (/teleop/leader_follow/state). The topics default to the /teleop/<name>/... convention, so only name and label are given.
# needs_armed: leader_follow publishes straight to the arm controllers, past the motion service's own refusal of moves, so robot_agent does
# not start it while GET /safety says disarmed and switches it off on a Disarm or a Stop (adapter hook safety_status; job FX).
TELEOP = {'functions': [{'name': 'leader', 'label': 'Leader arms'},
                        {'name': 'leader_follow', 'label': 'Leader follow', 'needs_armed': True}]}

# Named arm poses the operator can change (common layer; a site changes single keys). A pose not listed here comes from
# profile/<robot>.yaml. `poses` = {pose name: {'left': [7 degrees], 'right': [7 degrees], 'lift': metres, 'head': [2 degrees]}}:
# arm lists run joint1..joint7 (like kcare's ARM_CONFIGS); `lift` and `head` are optional. A key left out keeps the profile's
# value (the fingers always do). skills/_robot_data.pose() converts to radians and checks the joint limits.
# Per-joint names ({'arm_l_joint2': 30}) are still read. Seeded from profile/ffw_sg2.yaml, rounded to 0.1 degree:
# `ready` is what init_arm moves to, `pick_ready` is the pick stance. assumed: kinematics on the URDF, not measured.
# The seeded values below are the SG2's (the default robot). Another profile (AIWORKER_PROFILE=ffw_bg2) gets empty groups and
# keeps its own profile values: a number taught for one robot must not move the other.
_SG2 = os.environ.get('AIWORKER_PROFILE', '').strip() in ('', 'ffw_sg2')
_ARM_POSES_SG2 = {
    # ready, pick_ready, pre_ready and home are the values taught on the real robot (read from its agent, GET /skill-configs/layers,
    # 2026-12-18): the real robot's values are the common ones, so every SG2 site starts from them
    'ready': {'left': [-0.86, 3.9, 8.5, -75.69, 9.3, -16.78, -19.23], 'right': [-0.86, -3.9, -8.5, -75.69, -9.3, -16.78, 19.23]},
    'pick_ready': {'left': [17.89, 2.7, 10.07, -94.04, 11.3, -16.98, -19.95],
                   'right': [17.89, -2.7, -10.07, -94.04, -11.3, -16.98, 19.95]},
    'pre_ready': {'left': [75.48, 27.38, 31.35, -140.94, 22.99, -4.79, -34.4],
                  'right': [75.48, -27.38, -31.35, -140.94, -22.99, -4.79, 34.4]},
    'home': {'left': [0, 0, 0, 0, 0, 0, 0], 'right': [0, 0, 0, 0, 0, 0, 0]},
    'work_ready': {'left': [-42.6, 40.7, -73.7, -101.8, -23.3, 58.1, -73.3],
                   'right': [-42.6, -40.7, 73.7, -101.8, 23.3, 58.1, 73.3]},
    'grasp_ready': {'left': [-57.8, 37.1, -34.3, -100.7, 81.3, 46.1, 52.9],
                    'right': [-57.8, -37.1, 34.3, -100.7, -81.3, 46.1, -52.9]}}
ARM_CONFIGS = {'poses': _ARM_POSES_SG2 if _SG2 else {}}

# Names for the head, the lift and the grippers that moveh, lift and grip accept (common layer; a site changes single keys);
# the profile's own names stay and these add to them or replace them. head: degrees (pitch = head_joint1, positive = down;
# yaw = head_joint2, positive = left). lift: metres (0 = top, -0.5 = lowest on the SG2). grip: opening in mm.
# `open` and `close` of grip always stay the profile's widths. assumed: our choice of names and numbers, except lowest/open
# (URDF limit, maker's 107.6 mm); the head signs are not checked on the SG2.
HEAD_CONFIGS = {'pitch': {'straight': 0, 'down': 35, 'up': -10}, 'yaw': {'front': 0, 'left': 18, 'right': -18}} if _SG2 else {}
LIFT_CONFIGS = {'positions': {'top': 0.0, 'mid': -0.25, 'low': -0.5}} if _SG2 else {}
GRIP_CONFIGS = {'positions_mm': {'half': 50.0}} if _SG2 else {}

# Raw VLA episodes recorded from the dashboard's Record button (robot_agent /recorder; the recorder node is robot_teleop's, start it with
# `rec_run up` there, see its docs). data_dir: raw/ edits/ exports/ trash/ live in that folder (an absolute path is used as it is).
# `teleop: leader_follow`: Record switches robot_teleop's leader follow on (the UI does it after a Go to, before the countdown) and Stop switches it
# off; the follower then copies the leader while the pedal is held. A prompt is a random sentence from these templates, from the words the operator types (action, target_object, ...).
# assumed: our choice of fields, templates and synonyms; the SG2 recorder has not been run on the real robot yet.
RECORDER = {
    # <parent of the checkout>/aiworker_data/vla_train (robot_body data_dirs): the same folder on the lab PC, the robot PC (which
    # mounts that parent) and in the containers
    'data_dir': str(data_dirs.vla_train(Path(__file__).resolve().parents[2], 'aiworker')),
    'teleop': 'leader_follow',
    'prompts': {
        'fields': ['action', 'target_object', 'target_location', 'destination_object'],
        'templates': [
            '{action}',                                              # only the action (e.g. "go home")
            {'text': '{action} the {target_location}', 'not_actions': ['go']},   # action + place (e.g. "go to the bin" when the action is "go to")
            {'text': '{action} to the {target_location}', 'actions': ['go']},   # "go" + place: "go to the bin"
            '{action} the {destination_object}',                     # action + destination only
            '{action} the {target_object}',
            '{action} the {target_object} on the {target_location}',
            '{action} the {target_object} into the {destination_object}',
            '{action} the {target_object} from the {target_location} into the {destination_object}',
            '{action} the {target_object} from the {target_location} onto the {destination_object}',
        ],
        'synonyms': {'put': ['put', 'place'], 'pick': ['pick up', 'grab']},
    },
} if _SG2 else {}

# What a vision `find` does and counts as seen (docs/pick_place.md, "find"). Only the two thresholds are required: an
# entry left out switches that step off. assumed: measured with grounded-sam in the MuJoCo sim only, not on a robot
FIND_CONFIGS = {
    'box_threshold': 0.25,   # a box scoring below this is not seen; the size, shape and colour checks follow
    'text_threshold': 0.2,   # the detector's second floor, on the match with the words
    'look_head_ry': 35,      # head pitch before looking, degrees (positive = down) or a moveh name; none = as it is
    'trials': 2,             # pictures taken for names not yet found
    # hue ranges in degrees of the declared object colours (configs/grasp.json); a colour not here is not checked
    'colour_hues_deg': {'red': [340, 15], 'yellow': [45, 75], 'blue': [200, 260]},
    # a name that is not in the name table goes to the detector as text (docs/pick_place.md "find"); what it sees is
    # measured from the depth, so these only bound what counts as one thing standing on a surface
    'free_text': {
        'max_size_m': 0.3,      # a top wider than this (along x or y) is a surface, not a thing
        'min_height_m': 0.01,   # a thing must stand at least this far above the surface seen around it
        'assumed': True,        # our choice: not measured on a robot; the sim items are 4 to 10 cm high, 4 to 6 cm wide
    },
    # which of several things that match one word is taken: kcare_robot's selector (visionserve select_target_object)
    # with its `detect.object` profile: score 0.8, closeness of the camera-to-object distance to target_distance 0.1,
    # closeness to the picture centre 0.1. Without this entry the most confident one is taken.
    'select': {
        'weight': {'quality': 0.8, 'distance': 0.1, 'near': 0.1},
        'target_distance': 0.9,     # m, camera to object; kcare_robot's head camera value, NOT measured on this robot
        'distance_sigma': 0.01,     # m, the width of the closeness (a Gaussian), as kcare_robot declares it
        'near_point': 'center',     # the picture centre
        'assumed': True,            # the numbers are kcare_robot's (configs/tasks.py FIND_CONFIGS detect.object)
    },
}
