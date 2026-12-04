"""The AI Worker's config groups read by robot_agent (a site's edit in Global Configs replaces a whole group).

Plain data, no imports: it loads without robot_agent.
"""

# The AI server cards of this robot (robot_agent docs/ai_cards.md): created at a location that does not have them; the
# user then edits the lines in the dashboard. All on this machine. `find` looks with the camera while the `detector`
# card exists; delete the card and it answers from the simulation's ground truth.
# assumed: the owner's choice of models for this robot; the ports are the servers' usual ones
AI_CARDS = {
    'llm': {'kind': 'vlms', 'servers': [{'provider': 'ollama', 'url': 'http://127.0.0.1:11434',
                                         'model': 'qwen3-vl:8b-instruct'}]},
    'stt': {'kind': 'voices', 'servers': [{'url': 'http://127.0.0.1:8000',
                                           'model': 'deepdml/faster-whisper-large-v3-turbo-ct2'}]},
    # open vocabulary words
    'detector': {'kind': 'visions', 'skills': ['find', 'pick'],
                 'servers': [{'url': 'http://127.0.0.1:11435', 'model': 'grounded-sam'}]},
}

# What a vision `find` does and counts as seen (docs/pick_place.md, "find"). Only the two thresholds are required: an
# entry left out switches that step off. assumed: measured with grounded-sam in the MuJoCo sim only, not on a robot
FIND_CONFIGS = {
    'box_threshold': 0.25,   # a box scoring below this is not seen; the size, shape and colour checks follow
    'text_threshold': 0.2,   # the detector's second floor, on the match with the words
    'look_head_ry': 35,      # head pitch before looking, degrees (positive = down) or a moveh name; none = as it is
    'trials': 2,             # pictures taken for names not yet found
    # hue ranges in degrees of the declared object colours (configs/grasp.json); a colour not here is not checked
    'colour_hues_deg': {'red': [340, 15], 'yellow': [45, 75], 'blue': [200, 260]},
}
