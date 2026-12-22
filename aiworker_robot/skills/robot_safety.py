"""Safety skills of the REAL robot service (aiworker_robot/real): arm, disarm, stop and read its safety status.

The real service starts disarmed and refuses every move until an operator presses Arm (`robot_arm`, which is NOT a
planner skill: see its docstring). These skills only talk to it (POST /arm,
/disarm, /stop, GET /safety); on the sim's scene server those routes do not exist and the skills answer that.
They never raise and follow the same result shape as the motion skills.
"""
from ._common import answer, fail, skill
from ._motion_client import motion

SAFETY_KEYS = ('armed', 'estopped', 'stale', 'link')
OPERATOR = 'operator'  # the word of the Arm button (buttons.json): `robot_arm::by="operator"`


def _post(node, path, what):
    """POST a safety route and make its {success, message} the skill's result."""
    reply = motion(node).fetch(path, {}, ('success', 'message'))
    if reply['success'] is True:
        return answer(True, '%s: %s' % (what, reply['message']))
    return fail('hw_fault', '%s refused: %s' % (what, reply['message']))


@skill
def robot_arm(node=None, by=''):
    """Allow motion on the real robot: an OPERATOR action, only the dashboard's Arm button gives `by`.

    It is not in the manifest, so no planner is told it exists; a call without the operator word is refused.
    Refused too while e-stopped, with the link down or a stale joint state."""
    if by != OPERATOR:  # a planner or a typo never arms the robot
        return fail('software', 'robot_arm is an operator action: press Arm on the dashboard (it is not a planner step)')
    return _post(node, '/arm', 'robot_arm')


@skill
def robot_disarm(node=None):
    """Refuse motion again; the running goals are cancelled and the controllers hold."""
    return _post(node, '/disarm', 'robot_disarm')


@skill
def robot_stop(node=None):
    """Cancel the running goals now; the controllers hold where they are. Works armed or not."""
    return _post(node, '/stop', 'robot_stop')


@skill
def robot_safety(node=None):
    """Read the safety status (changes nothing): armed, estopped, stale, link, step and speed limits."""
    status = motion(node).fetch('/safety', None, SAFETY_KEYS)
    words = ['armed' if status['armed'] else 'disarmed']
    words += ['EMERGENCY STOP latched'] if status['estopped'] else []
    words += ['joint state stale'] if status['stale'] else []
    words += ['link down'] if status['link'] != 'ok' else []
    limits = 'step %s rad / %s m, speed %s rad/s' % (status.get('step_limit_rad'), status.get('step_limit_m'),
                                                     status.get('max_speed_rad_s'))
    return answer(True, 'robot_safety: %s (%s)' % (', '.join(words), limits),
                  **{key: status[key] for key in SAFETY_KEYS})
