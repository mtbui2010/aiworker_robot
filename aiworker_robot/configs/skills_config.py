"""Skill table read by robot_agent: skill name -> (module, function)."""

SKILL_CONFIGS = {
    'scene_info': ('aiworker_robot.skills.scene', 'scene_info'),  # read the scene server's /scene
    'look': ('aiworker_robot.skills.scene', 'look'),  # render one camera of the scene
}
