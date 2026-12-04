"""find with a camera: look down, RGB-D shot, the declared detector, and what of it really is the object asked.

The detector is the `detector` role of SERVER_CONFIGS, its settings are FIND_CONFIGS (configs/tasks.py), the object
names are configs/sage_namemap.OBJECTS, the object facts configs/grasp.json. Only the HEAD moves (to the declared
`look_head_ry`, before looking through the head camera); arms and lift never. Nothing here reads /scene.
"""
import importlib

from aiworker_robot.configs import sage_namemap
from aiworker_robot.skills import _grasp
from aiworker_robot.skills._common import SkillError, number
from aiworker_robot.skills._identify import identify
from aiworker_robot.skills._motion_client import cancel_requested
from aiworker_robot.skills.scene import rgbd_shot

ROLE = 'detector'  # the SERVER_CONFIGS role asked for
SOURCE = 'vision'
THRESHOLDS = ('box_threshold', 'text_threshold')  # keys of FIND_CONFIGS
HEAD_CAMERA = 'head_cam'  # the camera that moves with the head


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


def look(names, camera, detector, look_down=True):
    """The find result of the asked `names` seen by `camera`."""
    asked = known(names)
    settings = _settings()
    _stop_if_cancelled()
    if look_down and camera == HEAD_CAMERA and settings['look_head_ry'] is not None:
        tilt_head(settings['look_head_ry'])
    found, refused, pending = {}, {}, dict(asked)
    for _ in range(settings['trials']):  # a fresh picture for what the last one missed
        shot = _picture(camera)
        won, why = _seen(detector, shot, settings)
        refused.update(why)
        for name, thing in list(pending.items()):
            if thing['words'] in won:
                found[name] = _entry(thing['body'], won[thing['words']])
                del pending[name]
        if not pending:
            break
    _stop_if_cancelled()  # a stopped run gets no find
    missed = {name: refused.get(thing['words'], '') for name, thing in pending.items()}
    return _result(camera, {name: found[name] for name in asked if name in found}, missed)


def tilt_head(pitch):
    """Pitch the head to `pitch` (degrees or a name of moveh) before looking; the head only."""
    _stop_if_cancelled()
    head = importlib.import_module('aiworker_robot.skills.head')  # the motion skills are imported when first used
    moved = head.moveh(ry=pitch)  # refuses by itself on a latched e-stop or a cancelled run
    if not moved['isdone']:
        raise VisionError('the head did not tilt down: %s (look_down=false looks without moving it)' % moved.get('msg'),
                          moved.get('code') or 'hw_fault')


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


def _setting(config, name, low, high):
    """One number of FIND_CONFIGS inside [low, high]."""
    try:
        value = number(config.get(name), 'FIND_CONFIGS %s' % name)
    except SkillError as err:
        raise VisionError(str(err), 'software') from err
    if not low <= value <= high:
        raise VisionError('FIND_CONFIGS %s must be from %g to %g, got %s' % (name, low, high, value), 'software')
    return value


def _settings():
    """FIND_CONFIGS, checked. The thresholds are required; without the other entries that feature does nothing."""
    from robot_agent import skill_configs  # noqa: PLC0415  (declared_detector has shown it is there)

    config = skill_configs.FIND_CONFIGS
    settings = {name: _setting(config, name, 0.0, 1.0) for name in THRESHOLDS}
    settings['trials'] = int(_setting(config, 'trials', 1, 5)) if config.get('trials') is not None else 1
    settings['look_head_ry'] = config.get('look_head_ry')
    settings['colour_hues_deg'] = config.get('colour_hues_deg') or {}
    return settings


def _stop_if_cancelled():
    if cancel_requested():
        raise VisionError('cancelled', 'cancelled')


def _picture(camera):
    _stop_if_cancelled()
    shot = rgbd_shot(camera=camera)
    if not shot['isdone']:
        raise VisionError(shot['msg'], 'perception_unavailable')
    return shot


def _seen(detector, shot, settings):
    """identify() of one picture: EVERY known object is asked in one request, so that the names compete."""
    table = {thing['words']: thing['body'] for thing in sage_namemap.OBJECTS.values()}
    thresholds = {name: settings[name] for name in THRESHOLDS}
    _stop_if_cancelled()  # before the picture goes to the server
    try:
        from robot_agent.connect.pool import PoolProxy  # noqa: PLC0415

        prompt = ' '.join('%s.' % words for words in table)
        result = PoolProxy(detector.pool).predict(model=detector.model, image=shot['rgb_jpeg'], prompt=prompt,
                                                  **thresholds)
    except Exception as err:  # the server, the network or the client library
        raise VisionError('the detector %s failed: %s' % (detector.model, err), 'perception_unavailable') from err
    try:
        return identify(shot, result.detections, table, _grasp.facts()['objects'], settings['colour_hues_deg'],
                        settings['box_threshold'])
    except ImportError as err:  # no Pillow in this python
        raise VisionError('cannot read the picture: %s' % err, 'software') from err


def _entry(body, matches):
    """The result entry of one name, from its most confident thing."""
    best = max(matches, key=lambda one: one['score'])
    position = [round(value, 4) for value in best['centre']]
    return {'loc_3d': position, 'pose_3d': position + [0.0, 0.0, 0.0], 'body': body, 'source': SOURCE,
            'box': best['box'], 'score': round(best['score'], 3), 'count': len(matches)}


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
