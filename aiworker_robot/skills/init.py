"""init_arm: both arms, then lift and head, to the profile's `ready` pose, then both grippers open.

Opening drops anything held. The order is not checked against collisions (assumed safe from the sim's start).
"""
from . import _robot_data
from ._common import ARM_SIDES, fail, move_result, skill, speed_scale
from ._motion_client import MotionClient
from .arm import joint_names
from .grip import grip
from .head import PITCH_JOINT, YAW_JOINT
from .lift import LIFT_JOINT

READY_POSE = 'ready'


@skill
def init_arm(node=None, speed=1.0):
    """Bring the robot to its ready pose; stops at the first step that fails."""
    # every joint position of the ready pose
    ready = _robot_data.pose(READY_POSE)
    scale = speed_scale(speed)
    client = MotionClient()
    steps = (('arms', [name for arm in ARM_SIDES for name in joint_names(arm)]),
             ('lift and head', [LIFT_JOINT, PITCH_JOINT, YAW_JOINT]))
    for what, names in steps:
        result = move_result(client.move_joints({name: ready[name] for name in names}, scale), what)
        if not result['isdone']:
            return fail('init_arm: %s' % result['msg'])
    # last, open both grippers
    for arm in ARM_SIDES:
        result = grip(node, arm=arm, inputs='open', speed=scale)
        if not result['isdone']:
            return fail('init_arm: %s' % result['msg'])
    return {'isdone': True, 'msg': 'init_arm done: arms, lift and head ready, grippers open'}
