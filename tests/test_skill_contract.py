"""What every motion skill promises: a dict and never an exception, only the motion routes, stdlib imports."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import subprocess
import sys
import unittest
from pathlib import Path

from fake_motion_server import FakeMotionTest

from aiworker_robot.skills.arm import arm_joints, arm_pose, movej, movel, movet
from aiworker_robot.skills.grip import grip
from aiworker_robot.skills.head import moveh
from aiworker_robot.skills.init import init_arm
from aiworker_robot.skills.lift import dlift, lift

ROOT = Path(__file__).resolve().parents[1]
CALLS = [(arm_joints, {}), (arm_pose, {}), (movej, {'inputs': 'ready'}), (movel, {'dz': 0.01}),
         (movet, {'dz': 0.01}), (grip, {'inputs': 'close'}), (lift, {'inputs': -0.1}),
         (dlift, {'inputs': -0.1}), (moveh, {'ry': 10}), (init_arm, {})]
MOTION_ROUTES = {'/state', '/tool_pose', '/command'}


class Contract(FakeMotionTest):
    def test_the_skills_only_use_the_motion_routes(self):
        for func, params in CALLS:
            out = func(node=None, **params)  # the way robot_agent calls a skill
            self.assertTrue(out['isdone'], (func.__name__, out))
            self.assertTrue(out['msg'], func.__name__)
        self.assertEqual({path for _, path, _ in self.robot.requests}, MOTION_ROUTES)

    def test_garbage_parameters_are_a_failure_not_an_exception(self):
        for func, _ in CALLS:
            for params in ({'nonsense': 1}, {'speed': object()}, {'arm': 7}, {'inputs': {}}):
                out = func(None, **params)
                self.assertFalse(out['isdone'], (func.__name__, params, out))
                self.assertTrue(out['msg'])

    def test_garbage_from_the_server_is_a_failure_not_an_exception(self):
        self.robot.joints = {name: 'high' for name in self.robot.joints}
        self.robot.poses['left'] = {'position': None, 'quaternion': [0]}
        for func in (arm_joints, arm_pose):
            self.assertFalse(func(None)['isdone'], func.__name__)
        for func, params in ((movel, {'dz': 0.1}), (movet, {'dz': 0.1}), (dlift, {'inputs': 0.1}),
                             (grip, {'inputs': 'open'})):
            self.assertFalse(func(None, **params)['isdone'], func.__name__)


class Imports(unittest.TestCase):
    def test_importing_the_skills_loads_only_the_standard_library(self):
        # robot_body is the one package outside the standard library: only its stdlib part, robot_body.skill
        code = ('import sys\n'
                'before = set(sys.modules)\n'
                'from aiworker_robot.skills import arm, grip, head, init, lift\n'
                'new = set(sys.modules) - before\n'
                'ours = {"aiworker_robot", "robot_body"}\n'
                'extra = {name.split(".")[0] for name in new} - set(sys.stdlib_module_names) - ours\n'
                'assert not extra, extra\n'
                'body = {name for name in new if name.startswith("robot_body.")}\n'
                'wider = {name for name in body if name.split(".")[1] != "skill"}\n'
                'assert not wider, wider\n')
        done = subprocess.run([sys.executable, '-c', code], cwd=str(ROOT), capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)


if __name__ == '__main__':
    unittest.main()
