"""Name map of the planner's abstract actions onto this robot's skills (read by NamemapAdapter)."""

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
