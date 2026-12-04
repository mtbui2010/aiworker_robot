"""find with a camera: one RGB-D shot, the declared detector, the object centre from the depth; nothing moves.

The detector is the `detector` role of SERVER_CONFIGS and its thresholds are FIND_CONFIGS (configs/tasks.py), the
object names are configs/sage_namemap.OBJECTS, the object sizes configs/grasp.json. Nothing here reads /scene.
"""
from aiworker_robot.configs import sage_namemap
from aiworker_robot.skills import _grasp
from aiworker_robot.skills._common import SkillError, number
from aiworker_robot.skills._locate3d import NotSeen, centre_of
from aiworker_robot.skills._motion_client import cancel_requested
from aiworker_robot.skills.scene import rgbd_shot

ROLE = 'detector'  # the SERVER_CONFIGS role asked for
SOURCE = 'vision'
THRESHOLDS = ('box_threshold', 'text_threshold')  # keys of FIND_CONFIGS


class VisionError(Exception):
    """The look could not be made; `code` is one of robot_agent's failure codes."""

    def __init__(self, message, code):
        super().__init__(message)
        self.code = code


def declared_detector():
    """robot_agent's ServerRole of the detector, or None when none is declared. Declared but unusable raises."""
    try:
        from robot_agent.core.server_configs import server_role  # noqa: PLC0415
    except ImportError as err:
        if err.name == 'robot_agent':  # no agent at all (a bare script or test): nothing can declare a detector
            return None
        # an older agent cannot read the declaration: answering from the truth would be a silent fallback
        raise VisionError('needs a robot_agent with SERVER_CONFIGS (%s)' % err, 'unsupported') from err
    try:
        return server_role(ROLE, 'visions')
    except Exception as err:  # a bad entry, an unknown connection, no running agent
        raise VisionError(str(err), 'perception_unavailable') from err


def look(names, camera, detector):
    """The find result of the asked `names` seen by `camera`."""
    asked = known(names)
    thresholds = _thresholds()
    _stop_if_cancelled()
    shot = rgbd_shot(camera=camera)
    if not shot['isdone']:
        raise VisionError(shot['msg'], 'perception_unavailable')
    ins, missed = {}, {}
    for name, thing in asked.items():
        _stop_if_cancelled()  # before the picture goes to the server
        matches = _matches(detector, thing['words'], shot['rgb_jpeg'], thresholds)
        if not matches:
            missed[name] = ''
            continue
        try:
            ins[name] = _entry(shot, thing['body'], matches)
        except NotSeen as why:
            missed[name] = str(why)
    _stop_if_cancelled()  # a stopped run gets no find
    return _result(camera, ins, missed)


def known(names):
    """{asked name: {words, body}} from the robot's name table; a name it lacks is refused, never guessed."""
    asked, unknown = {}, []
    for name in names:
        key = ' '.join(name.lower().replace('_', ' ').split())
        key = key[len('pick '):] if key.startswith('pick ') else key  # a scene body name: pick_cube
        if key in sage_namemap.OBJECTS:
            asked[name] = sage_namemap.OBJECTS[key]
        else:
            unknown.append(name)
    if unknown:
        known = ', '.join(sage_namemap.OBJECTS)
        raise VisionError('unknown object %s (known: %s)' % (', '.join(unknown), known), 'unsupported')
    return asked


def _thresholds():
    """The two detector thresholds of FIND_CONFIGS, each a number from 0 to 1."""
    from robot_agent import skill_configs  # noqa: PLC0415  (declared_detector has shown it is there)

    values = {}
    for name in THRESHOLDS:
        try:
            values[name] = number(skill_configs.FIND_CONFIGS.get(name), 'FIND_CONFIGS %s' % name)
        except SkillError as err:
            raise VisionError(str(err), 'software') from err
        if not 0.0 <= values[name] <= 1.0:
            raise VisionError('FIND_CONFIGS %s must be from 0 to 1, got %s' % (name, values[name]), 'software')
    return values


def _stop_if_cancelled():
    if cancel_requested():
        raise VisionError('cancelled', 'cancelled')


def _same_thing(label, words):
    """Is a detection's label the thing asked for? (its words, or a part / a longer form of them)"""
    label = ' '.join(str(label).lower().split())
    return bool(label) and (label in words or words in label)


def _matches(detector, words, picture, thresholds):
    """The detections of `words` in the picture that reach the box threshold."""
    try:
        from robot_agent.connect.pool import PoolProxy  # noqa: PLC0415

        result = PoolProxy(detector.pool).predict(model=detector.model, image=picture,
                                                  prompt='%s.' % words, **thresholds)
    except Exception as err:  # the server, the network or the client library
        raise VisionError('the detector %s failed: %s' % (detector.model, err), 'perception_unavailable') from err
    return [seen for seen in result.detections
            if seen.conf >= thresholds['box_threshold'] and _same_thing(seen.cls, words)]


def _entry(shot, body, matches):
    """The result entry of one name, from its most confident match."""
    best = max(matches, key=lambda seen: seen.conf)
    left, upper, width, height = (float(value) for value in best.bbox)  # corner and size
    box = [left, upper, left + width, upper + height]
    position = [round(v, 4) for v in centre_of(shot, box, _grasp.facts()['objects'][body])]
    return {'loc_3d': position, 'pose_3d': position + [0.0, 0.0, 0.0], 'body': body, 'source': SOURCE,
            'box': box, 'score': round(float(best.conf), 3), 'count': len(matches)}


def _words_of(name, entry):
    text = '%s at %.3f, %.3f, %.3f (score %.2f)' % ((name,) + tuple(entry['loc_3d']) + (entry['score'],))
    if entry['count'] > 1:
        text += ', %d seen, the most confident one taken' % entry['count']
    return text


def _result(camera, ins, missed):
    """Done only when every asked name was located; what was located is reported either way."""
    said = ['%s not found%s' % (name, ': %s' % why if why else '') for name, why in missed.items()]
    said += [_words_of(name, entry) for name, entry in ins.items()]
    return {'isdone': not missed, 'code': 'absent' if missed else '',
            'msg': 'find (%s): %s' % (camera, '; '.join(said)), 'camera': camera, 'ins': ins}
