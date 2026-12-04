"""Golden traces: what each skill call sends to the robot service and what it answers.

tests/data/skill_golden.json holds the behaviour recorded BEFORE the shared client and wrapper of robot_body
(robot_body docs/api_contract.md). Record again only for a new case, never to make a change pass: an intended
change goes into tests/data/skill_golden_changes.json with the contract row that asks for it.

    python tests/skill_golden.py record      (needs robot_agent; refuses to overwrite an existing case)
"""
import base64
import importlib
import io
import json
import os
import socket
import sys
import threading
from array import array
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]  # the helpers next to the tests and the package

import fake_motion_server as fake  # noqa: E402
from fake_detector import FakeDetector, seen  # noqa: E402
from test_find_identity import coloured_shot  # noqa: E402
from test_locate3d import box_around, top  # noqa: E402
from test_rgbd_math import reply as small_rgbd  # noqa: E402

GOLDEN = HERE / 'data' / 'skill_golden.json'
CHANGES = HERE / 'data' / 'skill_golden_changes.json'
URL_VARIABLE = 'AIWORKER_SCENE_URL'
CUBE = {'mass_kg': 0.1, 'pos': [0.68, 0.22, 0.74]}
LEFT_FINGER = 'gripper_l_joint1'
HELD = 0.6  # finger angle with an object between the fingers
SEEN_CUBE = top(0.46, 0.12, 0.76)  # the top face the made-up head camera sees


class Handler(fake._Handler):
    """The fake motion server plus the other routes the pack asks; every request is written down."""

    def do_GET(self):
        robot = self.server.robot
        robot.trace.append(['GET', self.path])
        replies = {'/scene': {'scene': 'fake', 'items': {'pick_cube': CUBE}},
                   '/capabilities': {'backend': 'fake', 'provides': ['joints', 'gripper']},
                   '/health': {'ok': True, 'unsupported': []}}
        if robot.scene is not None:
            replies['/scene'] = robot.scene
        if self.path in replies:
            return self._reply(replies[self.path])
        url = urlsplit(self.path)
        if url.path == '/rgbd':
            camera = parse_qs(url.query)['camera'][0]
            if camera != 'head_cam':
                return self._reply({'error': 'unknown camera %r' % camera}, 404)
            return self._reply(*robot.rgbd)
        return super().do_GET()

    def do_POST(self):
        robot = self.server.robot
        raw = self.rfile.read(int(self.headers.get('Content-Length') or 0))
        body = json.loads(raw) if raw else None
        entry = ['POST', self.path, body]
        if self.path == '/command':
            entry.append(self.headers.get('X-Caller'))
        robot.trace.append(entry)
        if self.path in ('/estop', '/estop/clear'):
            return self._reply(fake.result('succeeded', 'done'))
        if self.path.startswith('/camera/'):
            known = self.path.endswith('/head_cam')
            return self._reply({'rgb': '', 'width': 640, 'height': 480} if known else {'error': 'unknown camera'},
                               200 if known else 404)
        if robot.http_error:
            return self._reply({'error': 'boom'}, robot.http_error)
        if self.path != '/command':
            return self._reply({'error': 'not found'}, 404)
        try:
            return self._reply(robot.command(body['capability'], body['command'], body['params']))
        except fake.Rejected as no:
            return self._reply(fake.result('rejected', no.msg, no.code))


def dead_url():
    """An address nothing listens on, of a port this process bound: the offline guard lets the connect
    through, so the answer is the system's own refusal, as recorded."""
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', 0))
        return 'http://127.0.0.1:%d' % probe.getsockname()[1]


def full_hand(robot):
    robot.joints[LEFT_FINGER] = HELD


def object_between_fingers(robot):
    robot.blocked[LEFT_FINGER] = HELD


def obstacle(robot):
    robot.fail_with = ('aborted', 'something in the way')


def server_error(robot):
    robot.http_error = 500


def no_depth(robot):
    robot.rgbd = ({'error': 'depth is not supported by the isaac backend'}, 501)


def short_depth(robot):
    robot.rgbd = (small_rgbd([1.0, 2.0]), 200)


def scene_without_positions(robot):
    robot.scene = {'scene': 'fake', 'items': {'pick_cube': {'mass_kg': 0.1}}}


def picture_of_cube(robot):
    """GET /rgbd shows one red cube seen from above: find checks the colour, so the picture is real."""
    from PIL import Image  # noqa: PLC0415  (only the vision cases need it, as find itself does)

    shot = coloured_shot([(SEEN_CUBE, 'red')])
    picture = io.BytesIO()
    Image.frombytes('RGB', (shot['width'], shot['height']), shot['rgb']).save(picture, 'PNG')
    body = small_rgbd(shot['depth_m'], shot['width'], shot['height'])
    robot.rgbd = (dict(body, rgb=base64.b64encode(picture.getvalue()).decode(),
                       intrinsics=shot['intrinsics'], camera_pose=shot['camera_pose']), 200)


def detector(answer=lambda words, image: [], broken=None):
    """Setup: a declared detector over the cube picture."""
    def setup(robot):
        picture_of_cube(robot)
        robot.detector = FakeDetector(answer)
        robot.detector.broken = broken
    return setup


def detector_without_depth(robot):
    detector()(robot)
    no_depth(robot)


def sees_cube(words, image):
    return [seen(words, box_around(SEEN_CUBE), 0.9)]


def sees_a_broken_box(words, image):
    found = seen(words, [0, 0, 1, 1], 0.9)
    found.bbox = [1.0, 2.0]  # two numbers, not four
    return [found]


# case name -> (skill 'module.function' or 'adapter.hook', parameters, setup of the fake, situation)
# situation: '' | 'down' (no server) | 'estop' (agent latch) | 'cancel' (agent run cancelled)
CASES = {
    'arm_joints': ('arm.arm_joints', {}, None, ''),
    'arm_joints_bad_arm': ('arm.arm_joints', {'arm': 'middle'}, None, ''),
    'arm_joints_down': ('arm.arm_joints', {}, None, 'down'),
    'arm_pose': ('arm.arm_pose', {'arm': 'right'}, None, ''),
    'movej_pose': ('arm.movej', {'inputs': 'ready'}, None, ''),
    'movej_offset': ('arm.movej', {'dr0': '10', 'speed': '0.5'}, None, ''),
    'movej_plan_step': ('arm.movej', {'r0': 5, 'isdone': True, 'msg': 'earlier'}, None, ''),
    'movej_misspelt': ('arm.movej', {'rr0': 5}, None, ''),
    'movej_nothing': ('arm.movej', {}, None, ''),
    'movej_over_limit': ('arm.movej', {'r1': -90}, None, ''),
    'movej_blocked': ('arm.movej', {'r0': 5}, obstacle, ''),
    'movej_server_error': ('arm.movej', {'r0': 5}, server_error, ''),
    'movej_down': ('arm.movej', {'r0': 5}, None, 'down'),
    'movej_estop': ('arm.movej', {'r0': 5}, None, 'estop'),
    'movej_cancelled_run': ('arm.movej', {'r0': 5}, None, 'cancel'),
    'movel': ('arm.movel', {'dz': 0.05}, None, ''),
    'movet': ('arm.movet', {'dx': 0.05}, None, ''),
    'grip_open': ('grip.grip', {'inputs': 'open'}, None, ''),
    'grip_close_on_object': ('grip.grip', {'inputs': 'close'}, object_between_fingers, ''),
    'grip_blocked': ('grip.grip', {'inputs': 'close'}, obstacle, ''),
    'grip_no_inputs': ('grip.grip', {}, None, ''),
    'lift': ('lift.lift', {'inputs': '-0.2'}, None, ''),
    'lift_over_limit': ('lift.lift', {'inputs': 1.0}, None, ''),
    'dlift': ('lift.dlift', {'inputs': -0.1}, None, ''),
    'dlift_no_inputs': ('lift.dlift', {}, None, ''),
    'moveh': ('head.moveh', {'ry': 10}, None, ''),
    'moveh_unknown_name': ('head.moveh', {'inputs': 'sideways'}, None, ''),
    'init_arm': ('init.init_arm', {}, None, ''),
    'init_arm_full_hand': ('init.init_arm', {}, full_hand, ''),
    'init_arm_blocked': ('init.init_arm', {}, obstacle, ''),
    'scene_info': ('scene.scene_info', {}, None, ''),
    'scene_info_down': ('scene.scene_info', {}, None, 'down'),
    'look': ('scene.look', {}, None, ''),
    'look_unknown_camera': ('scene.look', {'camera': 'nope'}, None, ''),
    'look_down': ('scene.look', {}, None, 'down'),
    'find': ('find.find', {'inputs': 'cube'}, None, ''),
    'find_absent': ('find.find', {'inputs': 'banana'}, None, ''),
    'find_nothing_asked': ('find.find', {}, None, ''),
    'find_down': ('find.find', {'inputs': 'cube'}, None, 'down'),
    'find_bad_scene': ('find.find', {'inputs': 'cube'}, scene_without_positions, ''),
    'find_vision': ('find.find', {'inputs': 'cube'}, detector(sees_cube), ''),
    'find_vision_absent': ('find.find', {'inputs': 'cube'}, detector(), ''),
    'find_vision_unknown_name': ('find.find', {'inputs': 'banana'}, detector(), ''),
    'find_vision_no_depth': ('find.find', {'inputs': 'cube'}, detector_without_depth, ''),
    'find_vision_broken_role': ('find.find', {'inputs': 'cube'}, detector(broken='unknown connection'), ''),
    'find_vision_bad_detection': ('find.find', {'inputs': 'cube'}, detector(sees_a_broken_box), ''),
    'find_vision_down': ('find.find', {'inputs': 'cube'}, detector(sees_cube), 'down'),
    'rgbd_shot': ('scene.rgbd_shot', {}, None, ''),
    'rgbd_shot_unknown_camera': ('scene.rgbd_shot', {'camera': 'nope'}, None, ''),
    'rgbd_shot_no_depth': ('scene.rgbd_shot', {}, no_depth, ''),
    'rgbd_shot_bad_reply': ('scene.rgbd_shot', {}, short_depth, ''),
    'rgbd_shot_down': ('scene.rgbd_shot', {}, None, 'down'),
    'pick': ('pick.pick', {'inputs': 'cube'}, object_between_fingers, ''),
    'pick_absent': ('pick.pick', {'inputs': 'banana'}, None, ''),
    'pick_bad_arm': ('pick.pick', {'inputs': 'cube', 'arm': 'middle'}, None, ''),
    'pick_misspelt': ('pick.pick', {'inputs': 'cube', 'arn': 'right'}, object_between_fingers, ''),
    'pick_occupied': ('pick.pick', {'inputs': 'cube'}, full_hand, ''),
    'pick_empty_after_lift': ('pick.pick', {'inputs': 'cube'}, None, ''),
    'pick_blocked': ('pick.pick', {'inputs': 'cube'}, obstacle, ''),
    'pick_estop': ('pick.pick', {'inputs': 'cube'}, None, 'estop'),
    'place': ('pick.place', {'inputs': '0.6,0.2,0.8'}, full_hand, ''),
    'place_empty_hand': ('pick.place', {'inputs': '0.6,0.2,0.8'}, None, ''),
    'grasp_succeed_empty': ('pick.grasp_succeed', {}, None, ''),
    'grasp_succeed_full': ('pick.grasp_succeed', {}, full_hand, ''),
    'grasp_succeed_down': ('pick.grasp_succeed', {}, None, 'down'),
    'hook_estop': ('adapter.estop', {}, None, ''),
    'hook_estop_clear': ('adapter.estop_clear', {}, None, ''),
    'hook_estop_down': ('adapter.estop', {}, None, 'down'),
    'hook_body_capabilities': ('adapter.body_capabilities', {}, None, ''),
    'hook_body_capabilities_down': ('adapter.body_capabilities', {}, None, 'down'),
}


def _skill(name):
    module, function = name.split('.')
    if module == 'adapter':
        from aiworker_robot.configs.adapter import Adapter
        return getattr(Adapter(), function)
    return getattr(importlib.import_module('aiworker_robot.skills.' + module), function)


def _plain(value, url):
    """JSON data without what differs between two runs: the port and float noise."""
    if isinstance(value, float):
        return round(value, 6) + 0.0  # + 0.0: no "-0.0"
    if isinstance(value, str):
        return value.replace(url, '<url>')
    if isinstance(value, dict):
        return {key: _plain(item, url) for key, item in value.items()}
    if isinstance(value, bytes):  # the picture of a shot
        return value.decode('ascii', 'replace')
    if isinstance(value, (list, tuple, array)):  # array: the depth of a shot
        return [_plain(item, url) for item in value]
    return value


def _agent_code(answer):
    """The failure code robot_agent reads off this answer today ('' for a success)."""
    from robot_agent.contract import SkillResult
    code = SkillResult.from_legacy(answer).code
    return code.value if code else ''


class Cleanups:
    """What FakeDetector.install needs of a TestCase."""

    def __init__(self):
        self.waiting = []

    def addCleanup(self, undo):
        self.waiting.append(undo)

    def run(self):
        while self.waiting:
            self.waiting.pop()()


def run_case(name):
    """{requests, answer} of one case against a fresh fake service."""
    from robot_agent.core import estop, run_control

    from aiworker_robot.skills import pick as pick_module

    target, params, setup, situation = CASES[name]
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    server.robot = robot = fake.FakeRobot()
    robot.trace, robot.http_error = [], None
    robot.scene, robot.detector = None, None
    robot.rgbd = (small_rgbd([1.0, 2.0, 3.0, 4.0, 0.0, 6.0]), 200)
    if setup:
        setup(robot)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = dead_url() if situation == 'down' else 'http://127.0.0.1:%d' % server.server_address[1]
    before = os.environ.get(URL_VARIABLE)
    os.environ[URL_VARIABLE] = url
    estop.reset()
    run_control.begin_run(None)
    pick_module._held.clear()
    stand_in = Cleanups()
    try:
        if robot.detector:
            robot.detector.install(stand_in)  # stands in for robot_agent's detector until the case ends
        if situation == 'estop':
            estop.press(None)
            run_control.begin_run(None)  # the latch alone, without the cancel of the press
        elif situation == 'cancel':
            run_control.request_cancel(None)
        answer = _skill(target)(None, **dict(params))
        return _plain({'requests': robot.trace, 'answer': answer}, url)
    finally:
        stand_in.run()  # before the caller imports robot_agent to read the answer's code
        estop.reset()
        run_control.begin_run(None)
        pick_module._held.clear()
        os.environ.pop(URL_VARIABLE) if before is None else os.environ.__setitem__(URL_VARIABLE, before)
        server.shutdown()
        server.server_close()


def record():
    """Add the cases the golden file does not have yet."""
    saved = json.loads(GOLDEN.read_text()) if GOLDEN.exists() else {}
    for name, case in CASES.items():
        if name not in saved:
            made = run_case(name)
            if not case[0].startswith('adapter.'):
                made['agent_code'] = _agent_code(made['answer'])
            saved[name] = made
            print('recorded', name)
    GOLDEN.write_text(json.dumps(saved, indent=1, sort_keys=True) + '\n')


if __name__ == '__main__':
    if sys.argv[1:] != ['record']:
        sys.exit(__doc__)
    record()
