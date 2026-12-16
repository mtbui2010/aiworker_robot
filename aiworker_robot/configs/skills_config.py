"""Skill table read by robot_agent: skill name -> (module, function).

The motion skills and find / pick / place need the scene server started with MOTION=1 (docs/motion_skills.md).
"""
from .nav_pack import NAV_SKILL_CONFIGS
from .real_pack import OPERATOR_SKILL_CONFIGS, REAL_SKILL_CONFIGS, VLA_SKILL_CONFIGS, real_mode, service_skills_wanted

SKILL_CONFIGS = {
    'scene_info': ('aiworker_robot.skills.scene', 'scene_info'),  # read the scene server's /scene
    'look': ('aiworker_robot.skills.scene', 'look'),  # render one camera of the scene
    'arm_joints': ('aiworker_robot.skills.arm', 'arm_joints'),
    'arm_pose': ('aiworker_robot.skills.arm', 'arm_pose'),
    'movej': ('aiworker_robot.skills.arm', 'movej'),
    'movel': ('aiworker_robot.skills.arm', 'movel'),
    'movet': ('aiworker_robot.skills.arm', 'movet'),
    'grip': ('aiworker_robot.skills.grip', 'grip'),
    'grip_state': ('aiworker_robot.skills.grip', 'grip_state'),  # read only: the openings of both grippers
    'lift': ('aiworker_robot.skills.lift', 'lift'),
    'dlift': ('aiworker_robot.skills.lift', 'dlift'),
    'lift_state': ('aiworker_robot.skills.lift', 'lift_state'),  # read only: the lift height
    'moveh': ('aiworker_robot.skills.head', 'moveh'),
    'head_state': ('aiworker_robot.skills.head', 'head_state'),  # read only: the head pitch and yaw
    'init_arm': ('aiworker_robot.skills.init', 'init_arm'),
    'move_to': ('aiworker_robot.skills.goto', 'move_to'),  # MoveTo of a robot with no base: names a place, moves nothing
    'find': ('aiworker_robot.skills.find', 'find'),  # vision by the detector AI card
    'pick': ('aiworker_robot.skills.pick', 'pick'),
    'place': ('aiworker_robot.skills.pick', 'place'),
    'grasp_succeed': ('aiworker_robot.skills.pick', 'grasp_succeed'),
}
# the safety skills of the REAL robot service (docs/real_robot.md) are listed only with AIWORKER_REAL_ROBOT=1 or for the SG2 sim
# (ROBOT=ffw_sg2*, the same service on MuJoCo): the BG2 sim's scene server has no routes for them, so its table stays what it was
if service_skills_wanted():
    SKILL_CONFIGS.update(REAL_SKILL_CONFIGS)
    SKILL_CONFIGS.update(OPERATOR_SKILL_CONFIGS)  # robot_arm: run by the Arm button, declared in no manifest
    if real_mode():  # vla_bin: the real robot only (rclpy for the cameras), in no manifest
        SKILL_CONFIGS.update(VLA_SKILL_CONFIGS)
    if not real_mode():  # navigate_to (the Map tab's goal, through Nav2): the SG2 sim only, in no manifest (job NV1)
        SKILL_CONFIGS.update(NAV_SKILL_CONFIGS)
