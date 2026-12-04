"""Golden traces: what each skill call sends to the robot service and what it answers.

tests/data/skill_golden.json holds the behaviour recorded BEFORE the shared client and wrapper of robot_body
(robot_body docs/api_contract.md). Record again only for a new case, never to make a change pass: an intended
change goes into tests/data/skill_golden_changes.json with the contract row that asks for it.

    python tests/skill_golden.py record      (needs robot_agent; refuses to overwrite an existing case)
"""
import importlib
import json
import os
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]  # the helpers next to the tests and the package

import fake_motion_server as fake  # noqa: E402

GOLDEN = HERE / 'data' / 'skill_golden.json'
CHANGES = HERE / 'data' / 'skill_golden_changes.json'
URL_VARIABLE = 'AIWORKER_SCENE_URL'
DOWN = 'http://127.0.0.1:1'  # nothing listens there
CUBE = {'mass_kg': 0.1, 'pos': [0.68, 0.22, 0.74]}
LEFT_FINGER = 'gripper_l_joint1'
HELD = 0.6  # finger angle with an object between the fingers


class Handler(fake._Handler):
    """The fake motion server plus the other routes the pack asks; every request is written down."""

    def do_GET(self):
        robot = self.server.robot
        robot.trace.append(['GET', self.path])
        replies = {'/scene': {'scene': 'fake', 'items': {'pick_cube': CUBE}},
                   '/capabilities': {'backend': 'fake', 'provides': ['joints', 'gripper']},
                   '/health': {'ok': True, 'unsupported': []}}
        if self.path in replies:
            return self._reply(replies[self.path])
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


def full_hand(robot):
    robot.joints[LEFT_FINGER] = HELD


def object_between_fingers(robot):
    robot.blocked[LEFT_FINGER] = HELD


def obstacle(robot):
    robot.fail_with = ('aborted', 'something in the way')


def server_error(robot):
    robot.http_error = 500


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
    if isinstance(value, (list, tuple)):
        return [_plain(item, url) for item in value]
    return value


def _agent_code(answer):
    """The failure code robot_agent reads off this answer today ('' for a success)."""
    from robot_agent.contract import SkillResult
    code = SkillResult.from_legacy(answer).code
    return code.value if code else ''


def run_case(name):
    """{requests, answer} of one case against a fresh fake service."""
    from robot_agent.core import estop, run_control

    from aiworker_robot.skills import pick as pick_module

    target, params, setup, situation = CASES[name]
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    server.robot = robot = fake.FakeRobot()
    robot.trace, robot.http_error = [], None
    if setup:
        setup(robot)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = DOWN if situation == 'down' else 'http://127.0.0.1:%d' % server.server_address[1]
    before = os.environ.get(URL_VARIABLE)
    os.environ[URL_VARIABLE] = url
    estop.reset()
    run_control.begin_run(None)
    pick_module._held.clear()
    try:
        if situation == 'estop':
            estop.press(None)
            run_control.begin_run(None)  # the latch alone, without the cancel of the press
        elif situation == 'cancel':
            run_control.request_cancel(None)
        answer = _skill(target)(None, **dict(params))
        return _plain({'requests': robot.trace, 'answer': answer}, url)
    finally:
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
