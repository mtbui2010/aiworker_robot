"""Where pick works from: which lift and arm moves bring a robot with a lift to its declared stance.

The stance (configs/grasp.json) is a lift height and a named pose with the hands high and clear of the table, because
`ready` puts the hands inside a bench at some lift heights. A robot that reports no lift has no stance. Plain data in,
plain steps out; pick runs them.
"""
from ._common import ARM_SIDES

LIFT_NEAR_M = 0.01   # a lift this close to a height is at that height
ARM_NEAR_RAD = 0.03  # an arm this close to every angle of the pose is in the pose


def _in_pose(state, pose, arm):
    prefix = 'arm_%s_' % ARM_SIDES[arm]
    return all(abs(state[name] - value) <= ARM_NEAR_RAD
               for name, value in pose.items() if name.startswith(prefix) and name in state)


def plan(state, pose, stance, full_arms):
    """[('lift', height) | ('movej', arm), ...] that reach the stance; None when the robot has no such lift.

    Arms that hold something are left where they are. Arms only move with the lift raised."""
    height = state.get(stance['lift_joint'])
    if height is None:
        return None
    moving = [arm for arm in ARM_SIDES if arm not in full_arms and not _in_pose(state, pose, arm)]
    low, travel = stance['lift_pick_m'], stance['lift_travel_m']
    if not moving and abs(height - low) <= LIFT_NEAR_M:
        return []
    steps = [('lift', travel)] if height < travel - LIFT_NEAR_M else []
    return steps + [('movej', arm) for arm in moving] + [('lift', low)]
