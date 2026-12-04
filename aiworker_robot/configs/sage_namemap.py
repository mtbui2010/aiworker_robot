"""Name map of the planner's abstract actions onto this robot's skills (read by NamemapAdapter)."""
from ..skills._motion_client import MotionClient, MotionError

SKILL_MAP = {  # abstract action -> skill name; the manifest wins when it names the action too
    'Observe': 'scene_info',
    'Look': 'look',
    'Find': 'find',
    'Pick': 'pick',
    'Place': 'place',
    'Verify': 'grasp_succeed',
}
NOOP_ACTIONS = set()  # no action is skipped silently
SUPPORTED_ACTIONS = set(SKILL_MAP)

# The objects a vision `find` knows: asked name (lower case; 'pick_cube' counts as 'cube') -> what the detector is asked
# for and the key of the object's size and grasp data (configs/grasp.json). A name not here is an error, never guessed.
# assumed: the words (not tried on the real detector); sourced: the things of sim/scenes/*.xml. Things that look alike
# (two red cylinders, two blue boxes) share one entry: find takes the most confident one seen.
OBJECTS = {
    'cube': {'words': 'red cube', 'body': 'pick_cube'},
    'cylinder': {'words': 'blue cylinder', 'body': 'pick_cylinder'},
    'block': {'words': 'yellow block', 'body': 'pick_block'},
    'red cylinder': {'words': 'red cylinder', 'body': 'pick_red_cyl_1'},
    'blue box': {'words': 'blue box', 'body': 'pick_blue_box_1'},
}


def health(node):
    """The /health answer of the robot service."""
    try:
        return MotionClient().health()
    except MotionError as exc:
        return {'ok': False, 'error': str(exc)}
