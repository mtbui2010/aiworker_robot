"""The skill of the Map tab's goal action in the SG2 SIM (job NV1): navigate_to, through Nav2 and the base service.

Listed in the skill table only for the SG2 sim, never with AIWORKER_REAL_ROBOT=1 (Nav2 is not started on the robot: docs/slam_navigation.md) and
never for the BG2 sim. It is in NO manifest: a planner is not told about it, the dashboard's Map tab runs it (MAP.goal, docs/slam_navigation.md).
"""
NAV_SKILL_CONFIGS = {'navigate_to': ('aiworker_robot.skills.navigate', 'navigate_to')}
