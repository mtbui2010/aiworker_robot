"""From a pixel of an RGB-D shot to a point in the robot base frame: robot_body.skill.rgbd's functions.

Conventions of GET /rgbd: docs/api.md.
"""
from robot_body.skill.rgbd import back_project, decode_depth, depth_at  # noqa: F401  (the skills' names)
