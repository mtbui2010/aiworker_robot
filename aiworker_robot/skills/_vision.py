"""find with a camera: look down, RGB-D shot, the declared detector, and what of it really is the object asked.

The detector is the AI card `detector` (configs/tasks.py AI_CARDS; its lines give server and model), its settings are
FIND_CONFIGS, the object names are configs/sage_namemap.OBJECTS, the object facts configs/grasp.json. Only the HEAD
moves (to the declared `look_head_ry`, before looking through the head camera); arms and lift never. Nothing here reads
/scene.
"""
import importlib
import os
import sys

from aiworker_robot.configs import sage_namemap
from aiworker_robot.skills import _grasp
from aiworker_robot.skills._common import SkillError, number
from aiworker_robot.skills._identify import identify
from aiworker_robot.skills._motion_client import cancel_requested
from aiworker_robot.skills.scene import rgbd_shot

CARD = 'detector'  # the AI card asked for
SOURCE = 'vision'
THRESHOLDS = ('box_threshold', 'text_threshold')  # keys of FIND_CONFIGS
HEAD_CAMERA = 'head_cam'  # the camera that moves with the head


class VisionError(Exception):
    """The look could not be made; `code` is one of robot_agent's failure codes."""

    def __init__(self, message, code):
        super().__init__(message)
        self.code = code


class NotConfigured(VisionError):
    """There is no `detector` card: the robot is not set up to find (the code mir_robot uses)."""

    def __init__(self):
        super().__init__("the AI card '%s' is not configured; create it in Connections → AI" % CARD, 'unsupported')


def _runs_a_robot():
    """False for a bare script or test: no robot is named and no agent runs, so there can be no card."""
    if os.environ.get('ROBOT_SKILLS_PKG'):  # set by robot_agent for the robot it runs
        return True
    state = sys.modules.get('robot_agent.state')  # whatever started an agent has imported it
    if state is None:
        return False
    try:
        state.current()
    except RuntimeError:
        return False
    return True


def declared_detector():
    """The `detector` AI card; None only for a bare script or test. A missing or unusable card raises."""
    if not _runs_a_robot():
        return None
    try:
        from robot_agent.core.ai_cards import CardNotConfigured, ai  # noqa: PLC0415
    except ImportError as err:
        # no agent, or an older one, cannot read the cards: answering from the truth would be a silent fallback
        raise VisionError('needs a robot_agent with AI cards (%s)' % err, 'unsupported') from err
    try:
        return ai(CARD, kind='visions')
    except CardNotConfigured as err:  # a running robot never answers from the truth
        raise NotConfigured() from err
    except Exception as err:  # a card that cannot serve, no running agent, a damaged location
        raise VisionError(str(err), 'perception_unavailable') from err


def reported_line(lines):
    """Of the card lines that served several requests the one to report: a reserve if any, else the last."""
    reserves = [line for line in lines if line['fallback']]
    return (reserves or lines)[-1]


def with_detector(result, used):
    """`result` plus the line of the detector card that served; the message says when it was a reserve."""
    result = dict(result, detector=dict(used))
    if used['fallback']:
        result['msg'] = '%s [%s: reserve %s (%s)]' % (result['msg'], CARD, used['label'], used['model'])
    return result


def look(names, camera, detector, look_down=True):
    """The find result of the asked `names` seen by `camera`."""
    asked = known(names)
    settings = _settings()
    _stop_if_cancelled()
    if look_down and camera == HEAD_CAMERA and settings['look_head_ry'] is not None:
        tilt_head(settings['look_head_ry'])
    found, refused, pending = {}, {}, dict(asked)
    lines = []  # the card line of each picture asked
    for _ in range(settings['trials']):  # a fresh picture for what the last one missed
        shot = _picture(camera)
        won, why = _seen(detector, shot, settings)
        lines.append(detector.used)
        refused.update(why)
        for name, thing in list(pending.items()):
            if thing['words'] in won:
                found[name] = _entry(thing['body'], won[thing['words']])
                del pending[name]
        if not pending:
            break
    _stop_if_cancelled()  # a stopped run gets no find
    missed = {name: refused.get(thing['words'], '') for name, thing in pending.items()}
    result = _result(camera, {name: found[name] for name in asked if name in found}, missed)
    return with_detector(result, reported_line(lines))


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
        prompt = ' '.join('%s.' % words for words in table)
        result = detector.predict(image=shot['rgb_jpeg'], prompt=prompt, **thresholds)  # the model is the line's
    except Exception as err:  # every line failed, or the client library
        raise VisionError('the %s failed: %s' % (CARD, err), 'perception_unavailable') from err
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
