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


def health(node):
    """The /health answer of the robot service."""
    try:
        return MotionClient().health()
    except MotionError as exc:
        return {'ok': False, 'error': str(exc)}
