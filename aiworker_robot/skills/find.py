"""Where is an object: answered from the scene server's GET /scene (simulation ground truth, not vision).

`find(node=None, inputs='cup,bottle', camera='head_cam')` returns {'isdone', 'ok', 'code', 'msg', 'ins': {asked name:
{'loc_3d', 'pose_3d', 'body', 'source'}}} in metres in the base frame. /scene reports no orientation, so the angles of
pose_3d are assumed zero. `camera` is accepted for the common skill signature; ground truth does not depend on it.
"""
from aiworker_robot.skills._common import skill
from aiworker_robot.skills.scene import scene_info

SOURCE = 'sim_ground_truth'  # tells the reader that no perception was involved
PREFIX = 'pick_'             # scene convention: graspable bodies are named pick_*


def _body_for(name, items):
    """The scene body meant by `name` ('cube', 'red cyl 1' or 'pick_cube'), or None."""
    key = name.lower().replace(' ', '_')
    return next((body for body in (key, PREFIX + key) if body in items), None)


def _entry(body, item):
    """One result record from a /scene item."""
    position = [float(v) for v in item['pos']]
    return {'loc_3d': position, 'pose_3d': position + [0.0, 0.0, 0.0], 'body': body, 'source': SOURCE}


def _find(inputs, camera):
    """The lookup itself; may raise on a malformed scene reply."""
    asked = inputs.split(',') if isinstance(inputs, str) else list(inputs or [])
    names = [str(n).strip() for n in asked if str(n).strip()]
    if not names:
        return {'isdone': False, 'msg': 'find: no object name given (inputs="cube,block")'}
    scene = scene_info()
    if not scene['isdone']:
        return scene  # the scene server's own failure message
    items = scene['items']
    bodies = {name: _body_for(name, items) for name in names}
    ins = {name: _entry(body, items[body]) for name, body in bodies.items() if body}
    missing = [name for name, body in bodies.items() if not body]
    if missing:
        msg = 'find: %s not found; the scene has %s' % (', '.join(missing), ', '.join(sorted(items)) or 'no items')
        return {'isdone': False, 'code': 'absent', 'msg': msg, 'ins': ins}
    return {'isdone': True, 'msg': 'found %s' % ', '.join(names), 'ins': ins, 'camera': camera}


@skill
def find(node=None, inputs=None, camera='head_cam', **params):
    """Locate the named objects; never raises."""
    try:
        return _find(inputs, camera)
    except Exception as exc:  # a skill reports, it does not crash the run
        return {'isdone': False, 'msg': 'find failed: %s: %s' % (type(exc).__name__, exc)}
