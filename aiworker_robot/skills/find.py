"""Where is an object: `find` follows the configuration. Stdlib only.

`find(node=None, inputs='cube,block', camera='head_cam', look_down=True, views=None, once=True)` returns {'isdone',
'ok', 'code', 'msg', 'ins': {asked name: {'loc_3d', 'pose_3d', 'body', 'source'}}}: loc_3d = the object centre in
metres in the base frame, body = the key of the object's grasp data (None for a free-text object that fits none: its
entry then has `facts`, measured from the depth). A running robot looks with `camera` and the `detector` AI card
(_vision.py; entries also have box, score, count; the result has `detector`, the card line that served). A missing or
unusable card is an error, never answered from the truth. Only a bare script or test (no agent, no named robot) reads
the scene server's GET /scene (simulation ground truth, `camera`, `views` and `once` not used). Orientation is not
reported (angles zero). A vision find also pushes the dashboard's camera picture (`log_data` `log_image`, _log_image.py):
black at the start, then the frame with every detection boxed and the located ones highlighted; never in the result.

`inputs` is kcare_robot's syntax `names[@place][|N]`: any text is an object name (the five names of
sage_namemap.OBJECTS are aliases with declared facts), '@place' a place of the site, '|N' the number of runs.
"""
from robot_body.skill.find import asked_names

from aiworker_robot.skills import _log_image, _places, _vision
from aiworker_robot.skills._common import card_model, skill
from aiworker_robot.skills.goto import move_to
from aiworker_robot.skills.scene import scene_info

SOURCE = 'sim_ground_truth'  # tells the reader that no perception was involved
# said in every such answer, so that the reader sees that no camera looked
TRUTH_NOTE = ' (simulator ground truth, not the camera: no robot is running here)'
PREFIX = 'pick_'             # scene convention: graspable bodies are named pick_*
# errors of our own code (robot_agent's list of skill bugs); any other one means find could not look
BUGS = (TypeError, NameError, AttributeError, ImportError, SyntaxError)
MAX_RUNS = 10  # the most runs one find asks for with '|N': each is a picture, and the head moves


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


def _parse(inputs):
    """(names, place or None, runs) of kcare_robot's syntax 'cup,bottle@table|3': names, optional @place, optional |N."""
    if not isinstance(inputs, str):  # a plan may give a list of names: no place, one run
        return asked_names(inputs), None, 1
    text, bar, count = inputs.rpartition('|')  # the run count is what follows the last bar
    if not bar:
        text, count = inputs, '1'
    caption, at, place = text.partition('@')  # the place is what follows the first @
    try:
        runs = int(count)
    except ValueError as err:
        raise _vision.VisionError('the run count after | must be a whole number, got %r' % count, 'software') from err
    if not 1 <= runs <= MAX_RUNS:
        raise _vision.VisionError('the run count after | must be 1 to %d, got %d' % (MAX_RUNS, runs), 'software')
    return asked_names(caption), (place.strip() or None) if at else None, runs


def _views(views):
    """The head positions to look from, in order: a list, or a text 'down;down,left'; [None] = FIND_CONFIGS look_head_ry."""
    if views is None or views == '':
        return [None]
    items = views.split(';') if isinstance(views, str) else list(views)
    return [item.strip() if isinstance(item, str) else item for item in items if str(item).strip()] or [None]


def _arrive(place):
    """Name the place the robot looks at; None when it is one of the site's, else find's failure (nothing moves)."""
    arrived = move_to(inputs=place)  # the robot has no base: this only checks the name, as the planner's MoveTo does
    if arrived['isdone']:
        return None
    return {'isdone': False, 'code': arrived.get('code') or 'absent', 'msg': 'find: %s' % arrived['msg']}


def _search(names, camera, look_down, detector, place, runs, views, once):
    """kcare_robot's find: `runs` times every view at `place`, and unless `once`, then at every place of the site."""
    def run(at):
        """One pass at `at`: each view in turn until something is found."""
        if at is not None:
            refused = _arrive(at)
            if refused:
                return refused
        result = None
        for view in views:
            result = _vision.look(names, camera, detector, look_down, view)
            if result['isdone']:
                return result
        return result

    result = None
    for _ in range(runs):
        result = run(place)
        if result['isdone']:
            return result
    if once:
        return result
    tried = _places.names()  # ENV: where else it may be
    for at in tried:
        result = run(at)
        if result['isdone']:
            return result
    return dict(result, msg='%s (also looked at %s)' % (result['msg'], ', '.join(tried) or 'no other place'))


def _find(inputs, camera, look_down, views, once):
    """Check the names, then answer by vision; a bare script or test is answered from the truth."""
    names, place, runs = _parse(inputs)
    if not names:
        return {'isdone': False, 'code': 'software', 'msg': 'find: no object name given (inputs="cube,block")'}
    detector = _vision.declared_detector()
    if detector is None:
        return _from_truth(names, camera)
    arguments = (_flag(look_down, 'look_down'), detector, place, runs, _views(views), _flag(once, 'once'))
    _log_image.blank(camera)  # the dashboard picture is black until this find has looked: not the last run's boxes
    return _search(names, camera, *arguments)


def body_of_held(name):
    """The grasp-data key of a HELD object by its name, when find looks with a camera: the hand covers the object, so
    the camera cannot be asked. None when find answers from the truth (or cannot be used): ask find then. Also None
    for a free-text name (see `held_by_text`): the name table has no key for it."""
    try:
        if _vision.declared_detector() is None:
            return None
        return _vision.resolve([name])[name]['body']
    except _vision.VisionError:
        return None  # find itself reports what is wrong


def held_by_text(name):
    """True when `name` is a free-text name of a running robot: pick measured the object, its hand now covers it, so
    the camera cannot be asked either (what pick measured is remembered by pick)."""
    try:
        return _vision.declared_detector() is not None and _vision.is_free(name)
    except _vision.VisionError:
        return False  # find itself reports what is wrong


@card_model('detector')
@skill
def find(node=None, inputs=None, camera='head_cam', look_down=True, views=None, once=True, **params):
    """Locate the named objects; never raises. `inputs` is kcare_robot's 'cup,bottle@table|3': free-text names (a name
    of the name table is an alias with declared facts), optional '@place', optional '|N' runs. A vision look through
    the head camera tilts the head down first (the head only; look_down=false leaves it), once per entry of `views`
    (head positions, e.g. 'down;down,left') until it finds; once=false then tries every place of the site."""
    try:
        return _find(inputs, camera, look_down, views, once)
    except _vision.VisionError as exc:
        return {'isdone': False, 'code': exc.code, 'msg': 'find: %s' % exc}
    except Exception as exc:  # a skill reports, it does not crash the run
        # bad data from the camera, the detector or the scene is "could not look", never "not there"
        code = 'software' if isinstance(exc, BUGS) else 'perception_unavailable'
        return {'isdone': False, 'code': code, 'msg': 'find failed: %s: %s' % (type(exc).__name__, exc)}
