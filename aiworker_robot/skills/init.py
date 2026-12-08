"""init_arm: both arms, then lift and head, to the profile's `ready` pose, then both grippers open.

Refused, with nothing moved, while a gripper holds something (it would be opened). A lift below the ready height is
raised first (the arms would swing through a bench from down there). Collisions are not checked.
"""
from . import _grasp, _robot_data, _stepper
from ._common import ARM_SIDES, SkillError, fail, joint_positions, move_result, skill, speed_scale
from ._motion_client import MotionClient
from .arm import joint_names
from .grip import grip
from .head import PITCH_JOINT, YAW_JOINT
from .lift import LIFT_JOINT

READY_POSE = 'ready'
RAISED_M = 0.0        # the top of the lift
LOW_M = 0.01          # a lift this far under its ready height counts as low


def _full_hand(state):
    """The first arm whose gripper holds something, or None."""
    data = _grasp.facts()
    for arm in ARM_SIDES:
        if _grasp.holds(state, arm, data):
            return arm
    return None


@skill
def init_arm(node=None, speed=1.0):
    """Bring the robot to its ready pose; stops at the first step that fails."""
    # every joint position of the ready pose
    ready = _robot_data.pose(READY_POSE)
    scale = speed_scale(speed)
    client = MotionClient()
    grippers = list(_grasp.facts()['gripper_joint'].values())
    try:
        state = joint_positions(client, grippers + [LIFT_JOINT])
    except SkillError as err:  # a gripper the service does not drive has no finger reading: say what that means
        if any(joint in str(err) for joint in grippers):
            return fail('software', 'init_arm refused: the grippers are not driven by this robot\'s service (it reports '
                        'no finger reading), so they cannot be opened as the last step; nothing moved')
        raise
    full = _full_hand(state)
    if full:  # nothing may move: the last step would drop it
        return fail('software',  # stop and report, never retried
                    'init_arm refused: the %s gripper holds something (place it, or open it with grip)' % full)
    steps = [('arms', {name: ready[name] for arm in ARM_SIDES for name in joint_names(arm)}),
             ('lift and head', {name: ready[name] for name in (LIFT_JOINT, PITCH_JOINT, YAW_JOINT)})]
    if state[LIFT_JOINT] < ready[LIFT_JOINT] - LOW_M:
        steps.insert(0, ('raise the lift', {LIFT_JOINT: RAISED_M}))
    for what, targets in steps:
        result = move_result(_stepper.go_joints(client, targets, scale), what)  # each step in as many clipped moves as needed
        if not result['isdone']:
            return fail(result['code'], 'init_arm: %s' % result['msg'])
    # last, open both grippers
    for arm in ARM_SIDES:
        result = grip(node, arm=arm, inputs='open', speed=scale)
        if not result['isdone']:
            return fail(result['code'], 'init_arm: %s' % result['msg'])
    return {'isdone': True, 'msg': 'init_arm done: arms, lift and head ready, grippers open'}
