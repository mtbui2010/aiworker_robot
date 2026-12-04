"""Where is an object: `find` follows the configuration. Stdlib only.

`find(node=None, inputs='cube,block', camera='head_cam', look_down=True)` returns {'isdone', 'ok', 'code', 'msg', 'ins':
{asked name:
{'loc_3d', 'pose_3d', 'body', 'source'}}}: loc_3d = the object centre in metres in the base frame, body = the key of
the object's grasp data. A running robot looks with `camera` and the `detector` AI card (_vision.py; entries also have
box, score, count; the result has `detector`, the card line that served). A missing or unusable card is an error, never
answered from the truth. Only a bare script or test (no agent, no named robot) reads the scene server's GET /scene
(simulation ground truth, `camera` not used). Orientation is not reported (angles zero).
"""
from aiworker_robot.skills import _vision
from aiworker_robot.skills._common import skill
from aiworker_robot.skills.scene import scene_info

SOURCE = 'sim_ground_truth'  # tells the reader that no perception was involved
# said in every such answer, so that the reader sees that no camera looked
TRUTH_NOTE = ' (simulator ground truth, not the camera: no robot is running here)'
PREFIX = 'pick_'             # scene convention: graspable bodies are named pick_*
# errors of our own code (robot_agent's list of skill bugs); any other one means find could not look
BUGS = (TypeError, NameError, AttributeError, ImportError, SyntaxError)


def _body_for(name, items):
    """The scene body meant by `name` ('cube', 'red cyl 1' or 'pick_cube'), or None."""
    key = name.lower().replace(' ', '_')
    return next((body for body in (key, PREFIX + key) if body in items), None)


def _entry(body, item):
    """One result record from a /scene item."""
    position = [float(v) for v in item['pos']]
    return {'loc_3d': position, 'pose_3d': position + [0.0, 0.0, 0.0], 'body': body, 'source': SOURCE}


def _from_truth(names, camera):
    """The answer of the simulation itself; may raise on a malformed scene reply."""
    scene = scene_info()
    if not scene['isdone']:
        return scene  # the scene server's own failure message
    items = scene['items']
    bodies = {name: _body_for(name, items) for name in names}
    ins = {name: _entry(body, items[body]) for name, body in bodies.items() if body}
    missing = [name for name, body in bodies.items() if not body]
    if missing:
        msg = 'find: %s not found; the scene has %s' % (', '.join(missing), ', '.join(sorted(items)) or 'no items')
        return {'isdone': False, 'code': 'absent', 'msg': msg + TRUTH_NOTE, 'ins': ins}
    msg = 'found %s' % ', '.join(names) + TRUTH_NOTE
    return {'isdone': True, 'msg': msg, 'ins': ins, 'camera': camera}


def _flag(value, name):
    """True / False, also as the text a command line gives."""
    word = str(value).strip().lower()
    if word in ('true', '1', 'yes', 'on'):
        return True
    if word in ('false', '0', 'no', 'off'):
        return False
    raise _vision.VisionError('%s must be true or false, got %r' % (name, value), 'software')


def _find(inputs, camera, look_down):
    """Check the names, then answer by vision; a bare script or test is answered from the truth."""
    asked = inputs.split(',') if isinstance(inputs, str) else list(inputs or [])
    names = [str(n).strip() for n in asked if str(n).strip()]
    if not names:
        return {'isdone': False, 'code': 'software', 'msg': 'find: no object name given (inputs="cube,block")'}
    detector = _vision.declared_detector()
    if detector is None:
        return _from_truth(names, camera)
    return _vision.look(names, camera, detector, _flag(look_down, 'look_down'))


def body_of_held(name):
    """The grasp-data key of a HELD object by its name, when find looks with a camera: the hand covers the object, so
    the camera cannot be asked. None when find answers from the truth (or cannot be used): ask find then."""
    try:
        if _vision.declared_detector() is None:
            return None
        return _vision.known([name])[name]['body']
    except _vision.VisionError:
        return None  # find itself reports what is wrong


@skill
def find(node=None, inputs=None, camera='head_cam', look_down=True, **params):
    """Locate the named objects; never raises. A vision look through the head camera tilts the head down first
    (the head only; look_down=false leaves it)."""
    try:
        return _find(inputs, camera, look_down)
    except _vision.VisionError as exc:
        return {'isdone': False, 'code': exc.code, 'msg': 'find: %s' % exc}
    except Exception as exc:  # a skill reports, it does not crash the run
        # bad data from the camera, the detector or the scene is "could not look", never "not there"
        code = 'software' if isinstance(exc, BUGS) else 'perception_unavailable'
        return {'isdone': False, 'code': code, 'msg': 'find failed: %s: %s' % (type(exc).__name__, exc)}
