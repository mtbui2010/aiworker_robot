"""Real run for docs/explain/10_anatomy_of_a_skill.md: the `grip` skill, end to end, against the fake motion server.

Usage (from the repo root):
    PYTHONPATH=.:<robot_body>:<robot_agent> python docs/explain/tools/anatomy_demo.py
Nothing here touches a robot, a docker container, a sim port or the network: the fake server listens on a
free local port chosen by the OS, and offline_guard refuses every other connection.
"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]  # this repo
sys.path.insert(0, str(ROOT / 'tests'))  # the fake server lives with the tests

import offline_guard  # noqa: E402,F401  (first: refuses any connection except to our own local ports)
from fake_motion_server import FakeMotionTest  # noqa: E402
from robot_agent.contract.manifest import Manifest  # noqa: E402

from aiworker_robot.skills._motion_client import MotionClient  # noqa: E402
from aiworker_robot.skills.grip import grip  # noqa: E402


def show(title, value):
    """One labelled line of output."""
    print('%-26s %s' % (title, value))


class Demo(FakeMotionTest):
    def runTest(self):  # one run, printed in the order of the page
        self.part1_the_spec()
        self.part2_the_arguments()
        self.part3_what_went_over_the_wire()
        self.part4_the_failures()

    def part1_the_spec(self):
        """The SkillSpec the agent reads: the declaration, not the code."""
        spec = Manifest.from_yaml(ROOT / 'aiworker_robot' / 'configs' / 'manifest.yaml').skill('grip')
        print('== 1. SkillSpec of grip (manifest.yaml) ==')
        for key in ('name', 'action', 'param_names', 'required_params', 'interruptible', 'version'):
            show(key, getattr(spec, key))
        show('errors', [e.value for e in spec.errors])

    def part2_the_arguments(self):
        """The same call with three kinds of `inputs`, and the result dict each gives."""
        print('== 2. arguments -> result ==')
        for inputs in ('close', 'open', '53.8'):
            out = grip(None, arm='left', inputs=inputs)
            show('inputs=%r' % inputs, json.dumps(out, sort_keys=True))

    def part3_what_went_over_the_wire(self):
        """What the fake server was asked: the width in metres, not the millimetres of the caller."""
        print('== 3. the POSTs the fake server received ==')
        for path, raw in self.robot.received:
            show(path, raw.decode())

    def part4_the_failures(self):
        """Each way a grip can fail and the failure code it carries."""
        print('== 4. failures: (isdone, code, msg, POSTs sent) ==')
        cases = [('no inputs', lambda: grip(None)),
                 ('inputs=wide', lambda: grip(None, inputs='wide')),
                 ('arm=both', lambda: grip(None, arm='both', inputs='open')),
                 ('force=3 (unknown)', lambda: grip(None, inputs='open', force=3)),
                 ('width 500 mm', lambda: grip(None, inputs=500)),
                 ('motor off (aborted)', lambda: self.close_with(fail_with=('aborted', 'motor off'))),
                 ('object in the way', lambda: self.close_with(stop_at=0.7)),
                 ('canceled close', lambda: self.close_with(stop_at=0.7, status='canceled'))]
        for label, call in cases:
            self.robot.received.clear()  # count only the POSTs of this case
            out = call()
            show(label, (out['isdone'], out['code'], out['msg'], len(self.robot.received)))
        self.set_scene_url('http://127.0.0.1:1')  # nobody listens there
        out = grip(None, inputs='open')
        show('server down', (out['isdone'], out['code'], out['msg']))

    def close_with(self, fail_with=None, stop_at=None, status='aborted'):
        """Close the left gripper while the fake robot misbehaves in one way, then put it right."""
        robot = self.robot
        robot.joints['gripper_l_joint1'] = 0.0  # start fully open
        robot.fail_with = fail_with
        if stop_at is not None:
            robot.blocked['gripper_l_joint1'], robot.blocked_status = stop_at, status
        try:
            return grip(None, inputs='close')
        finally:
            robot.fail_with, robot.blocked, robot.blocked_status = None, {}, 'aborted'


class Exercise(FakeMotionTest):
    """The exercise of the page: a test of your own for `grip`, and proof that it can go red."""

    def check_sixty_mm(self):
        """The test: 60 mm opens the gripper to 60 mm and asks the service for 0.06 m."""
        out = grip(None, arm='right', inputs='60')
        assert out['isdone'] and out['opening_mm'] == 60.0, \
            'isdone=%s code=%s' % (out['isdone'], out['code'])  # the result says 60 mm
        assert self.robot.received, 'nothing was sent'  # the server was asked
        sent = json.loads(self.robot.received[-1][1])['params']['width']
        assert sent == 0.06, 'width sent: %r' % sent  # in metres, not millimetres

    def runTest(self):
        self.check_sixty_mm()
        show('real skill', 'green')
        # the mutation: the skill forgets to turn mm into m (a typical slip); the test must notice
        real_move = MotionClient.move_gripper
        MotionClient.move_gripper = lambda me, name, width_m, scale=1.0: real_move(me, name, width_m * 1000, scale)
        try:
            self.check_sixty_mm()
            show('mutated skill', 'green (the test is useless)')
        except AssertionError as exc:
            show('mutated skill', 'RED: %s' % str(exc)[:70])
        finally:
            MotionClient.move_gripper = real_move  # put the real one back


if __name__ == '__main__':
    # `exercise` as the first argument runs the exercise, else the walk of the page
    (Exercise if sys.argv[1:] == ['exercise'] else Demo)().debug()  # the prints are the output
