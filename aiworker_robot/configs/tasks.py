"""The AI Worker's config groups read by robot_agent (a site's edit in Global Configs replaces a whole group).

Plain data, no imports: it loads without robot_agent.
"""

# Which model on which AI-server connection, by role (robot_agent docs/server_warmup.md). `find` looks with the camera
# when `detector` is declared; leave the role out and it answers from the simulation's ground truth.
# assumed: the owner's choice for this robot (open vocabulary words)
SERVER_CONFIGS = {
    'detector': {'kind': 'visions', 'connection': 'visionserve', 'model': 'grounded-sam'},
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
