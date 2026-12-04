"""The AI Worker's config groups read by robot_agent (a site's edit in Global Configs replaces a whole group).

Plain data, no imports: it loads without robot_agent.
"""

# Which model on which AI-server connection, by role (robot_agent docs/server_warmup.md). `find` looks with the camera
# when `detector` is declared; leave the role out and it answers from the simulation's ground truth.
# sourced: the model is the one kcare_robot configures.
SERVER_CONFIGS = {
    'detector': {'kind': 'visions', 'connection': 'visionserve', 'model': 'rfdetr-gdino-sam-etri'},
}

# What a vision `find` counts as seen; assumed: kcare_robot's detect_object values, not tuned on this robot
FIND_CONFIGS = {
    'box_threshold': 0.35,   # a box scoring below this is not seen
    'text_threshold': 0.3,   # the detector's second floor, on the match with the words
}
