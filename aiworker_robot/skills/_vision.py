"""find with a camera: look down, RGB-D shot, the declared detector, and what of it really is the object asked.

The detector is the AI card `detector` (configs/tasks.py AI_CARDS; its lines give server and model), its settings are
FIND_CONFIGS, the aliases of object names are configs/sage_namemap.OBJECTS (any other text goes to the detector as it
is and is measured from the depth), the object facts configs/grasp.json. Only the HEAD
moves (to the declared `look_head_ry`, before looking through the head camera); arms and lift never. Nothing here reads
/scene.
"""
import importlib
import math
import os
import sys

from robot_body.skill.find import found
from robot_body.skill.stop import stop_if_cancelled

from aiworker_robot.configs import sage_namemap, tasks
from aiworker_robot.skills import _grasp, _log_image
from aiworker_robot.skills._common import SkillError, number
from aiworker_robot.skills._identify import declared_fit, free_boxes, identify
from aiworker_robot.skills._locate3d import NotSeen, seen_free
from aiworker_robot.skills._select import choose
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


def look(names, camera, detector, look_down=True, view=None):
    """The find result of the asked `names` seen by `camera`; `view` = the head position to look from (default:
    FIND_CONFIGS look_head_ry)."""
    asked = resolve(names)
    settings = _settings()
    _stop_if_cancelled()
    aim = settings['look_head_ry'] if view is None else view
    if look_down and camera == HEAD_CAMERA and aim is not None:
        tilt_head(aim)
    found, refused, pending = {}, {}, dict(asked)
    lines = []  # the card line of each picture asked
    for _ in range(settings['trials']):  # a fresh picture for what the last one missed
        shot = _picture(camera)
        detections = []  # everything the detector returns for this picture, for the dashboard image
        won, why, free = _seen(detector, shot, settings, asked, detections)
        lines.append(detector.used)
        refused.update(why)
        for name, thing in list(pending.items()):
            if thing['body'] is not None and thing['words'] in won:  # a name of the table
                found[name] = _entry(thing['body'], won[thing['words']])
                del pending[name]
            elif thing['body'] is None and free.get(thing['words']):  # any other text
                found[name] = _free_entry(free[thing['words']], settings, (shot['width'], shot['height']))
                del pending[name]
        if not pending:
            break
    _stop_if_cancelled()  # a stopped run gets no find
    missed = {name: refused.get(thing['words'], '') for name, thing in pending.items()}
    located = {name: found[name] for name in asked if name in found}
    result = _result(camera, located, missed, {name for name in found if asked[name]['body'] is None})
    _log_image.show(shot, camera, list(asked), detections, located)  # found or not: what the robot saw (never raises)
    return with_detector(result, reported_line(lines))


def tilt_head(view):
    """Move the head to `view` before looking: degrees or a name of moveh ('down'), or names ('down,left'); head only."""
    _stop_if_cancelled()
    head = importlib.import_module('aiworker_robot.skills.head')  # the motion skills are imported when first used
    several = isinstance(view, str) and ',' in view  # 'down,left' is two axes: moveh reads those as names
    moved = head.moveh(inputs=view) if several else head.moveh(ry=view)  # refuses by itself on e-stop or cancel
    if not moved['isdone']:
        raise VisionError('the head did not tilt down: %s (look_down=false looks without moving it)' % moved.get('msg'),
                          moved.get('code') or 'hw_fault')


def _plain(name):
    """A name as compared: lower case, blanks and underscores as one blank."""
    return ' '.join(str(name).lower().replace('_', ' ').split())


def resolve(names):
    """{asked name: {words, body}}: what the detector is asked for and the key of the grasp data.

    The robot's name table (sage_namemap.OBJECTS) holds ALIASES: 'cube' means 'red cube' and has declared facts. Any
    other text goes to the detector as it is, like kcare_robot's find; its body is None until a look says what it is."""
    by_words = {thing['words']: thing for thing in sage_namemap.OBJECTS.values()}
    asked = {}
    for name in names:
        text = _plain(name)
        key = text[len('pick '):] if text.startswith('pick ') else text  # a scene body name: pick_cube
        thing = sage_namemap.OBJECTS.get(key) or by_words.get(key)  # 'red cube' is the cube too
        asked[name] = dict(thing) if thing else {'words': text, 'body': None}  # free text keeps all its words
    return asked


def is_free(name):
    """True when `name` is not one of the table's (an alias or its words): it goes to the detector as text."""
    return resolve([name])[name]['body'] is None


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
    # free-text names: a group saved before these entries existed has none, so the declared ones stand in (tasks.py)
    free = config.get('free_text') or tasks.FIND_CONFIGS['free_text']
    settings['free_max_size_m'] = _setting(free, 'max_size_m', 0.01, 2.0)
    settings['free_min_height_m'] = _setting(free, 'min_height_m', 0.001, 0.2)
    settings['select'] = config.get('select') or tasks.FIND_CONFIGS['select']  # how several matches are told apart
    return settings


def _stop_if_cancelled():
    stop_if_cancelled(cancel_requested, VisionError)


def _picture(camera):
    _stop_if_cancelled()
    shot = rgbd_shot(camera=camera)
    if not shot['isdone']:
        raise VisionError(shot['msg'], 'perception_unavailable')
    return shot


def _seen(detector, shot, settings, asked, record=None):
    """What one picture shows of the `asked` names: (won, refused, free).

    One request names every object of the table when a table name is asked (so that those names compete), plus every
    free-text word asked. `record`, a list, gets every detection the card returned. `won` = {words: things} of the table names (identify), `free` = {word: candidates} of the
    free-text words, `refused` = {words: why a boxed thing was refused}."""
    table = {thing['words']: thing['body'] for thing in sage_namemap.OBJECTS.values()}
    asks_table = any(thing['body'] is not None for thing in asked.values())
    free = list(dict.fromkeys(thing['words'] for thing in asked.values() if thing['body'] is None))
    thresholds = {name: settings[name] for name in THRESHOLDS}
    _stop_if_cancelled()  # before the picture goes to the server
    try:
        prompt = ' '.join('%s.' % words for words in (list(table) if asks_table else []) + free)
        result = detector.predict(image=shot['rgb_jpeg'], prompt=prompt, **thresholds)  # the model is the line's
    except Exception as err:  # every line failed, or the client library
        raise VisionError('the %s failed: %s' % (CARD, err), 'perception_unavailable') from err
    if record is not None:
        record.extend(result.detections)  # kept for the picture shown on the dashboard
    try:
        sizes = _grasp.facts()['objects']
        won, refused = ({}, {})
        if asks_table:
            won, refused = identify(shot, result.detections, table, sizes, settings['colour_hues_deg'],
                                    settings['box_threshold'])
        candidates, why = _free_candidates(shot, result.detections, free, table, sizes, settings)
        return won, dict(refused, **why), candidates
    except ImportError as err:  # no Pillow in this python
        raise VisionError('cannot read the picture: %s' % err, 'software') from err


def _free_candidates(shot, detections, free, table, sizes, settings):
    """({word: [candidate]}, {word: why a box was refused}) of the free-text words: every box that says the word and
    shows a thing standing on a surface. A thing that fits a declared object takes that object's facts."""
    boxes = free_boxes(detections, free, settings['box_threshold'])
    bodies = list(dict.fromkeys(table.values()))  # the declared objects, in table order
    found, refused = {}, {}
    for word, matches in boxes.items():
        for score, box in matches:
            try:
                found.setdefault(word, []).append(_candidate(shot, box, score, sizes, bodies, settings))
            except NotSeen as why:
                refused.setdefault(word, str(why))
    return found, refused


def _candidate(shot, box, score, sizes, bodies, settings):
    """One boxed thing as a candidate: its centre, grasp-data key (None = measured, then `facts`), score and where it is."""
    snapped = declared_fit(shot, box, sizes, bodies, settings['colour_hues_deg'])
    if snapped:
        body, centre, facts = snapped[0], snapped[1], None
    else:
        body = None
        centre, facts, _ = seen_free(shot, box, settings['free_max_size_m'], settings['free_min_height_m'])
    eye = shot['camera_pose']['pos']  # the camera, in the base frame
    return {'score': score, 'box': box, 'centre': centre, 'body': body, 'facts': facts,
            'distance': math.dist(eye, centre), 'pixel': ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)}


def _free_entry(candidates, settings, image_size):
    """The result entry of a free-text name: the candidate the selection rule (_select) takes."""
    best = candidates[choose(candidates, settings['select'], image_size)]
    position = [round(value, 4) for value in best['centre']]
    entry = {'loc_3d': position, 'pose_3d': position + [0.0, 0.0, 0.0], 'body': best['body'], 'source': SOURCE,
             'box': best['box'], 'score': round(best['score'], 3), 'count': len(candidates)}
    if best['facts'] is not None:  # nothing declared: pick works from what was measured
        entry['facts'] = best['facts']
    return entry


def _entry(body, matches):
    """The result entry of one name, from its most confident thing."""
    best = max(matches, key=lambda one: one['score'])
    position = [round(value, 4) for value in best['centre']]
    return {'loc_3d': position, 'pose_3d': position + [0.0, 0.0, 0.0], 'body': body, 'source': SOURCE,
            'box': best['box'], 'score': round(best['score'], 3), 'count': len(matches)}


def _words_of(name, entry, ruled):
    text = '%s at %.3f, %.3f, %.3f (score %.2f)' % ((name,) + tuple(entry['loc_3d']) + (entry['score'],))
    if entry['count'] > 1:  # a free-text name is told apart by score and distance, a table name by score alone
        text += ', %d seen, %s taken' % (entry['count'], 'the best by score and distance' if ruled
                                         else 'the most confident one')
    return text


def _result(camera, ins, missed, ruled=frozenset()):
    """Done only when every asked name was located; what was located is reported either way. `ruled` = the names
    chosen by the selection rule."""
    said = ['%s not found%s' % (name, ': %s' % why if why else '') for name, why in missed.items()]
    said += [_words_of(name, entry, name in ruled) for name, entry in ins.items()]
    return found(camera, ins, said, missing=missed)  # the shape every robot's find answers with
