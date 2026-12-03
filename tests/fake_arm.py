"""A fake robot for the find / pick / place tests: it stands in for the motion primitives and the scene server.

Every call is written to `calls` in order, so a test can check what moved, and in which order.
"""
from types import SimpleNamespace
from unittest import mock

from aiworker_robot.skills import find as find_module
from aiworker_robot.skills import pick as pick_module

OPEN_RAD = 0.0    # gripper joint reading when fully open
CLOSED_RAD = 1.1  # gripper joint reading when closed on nothing
HOLD_RAD = 0.6    # reading when the fingers stopped on an object


class FakeArm:
    """Scene items and gripper state, plus switches that make one chosen call fail."""

    def __init__(self, items=None):
        self.items = dict(items or {})  # body name -> [x, y, z]
        self.calls = []                 # ('find',) / ('movej', arm, name) / ('movel', arm, pose) / ...
        self.gripper = {'left': OPEN_RAD, 'right': OPEN_RAD}
        self.close_stops_at = HOLD_RAD  # CLOSED_RAD = the fingers close on nothing
        self.orientation = [180.0, -45.0, 0.0]  # what arm_pose reports
        self.fail = lambda call: None   # call -> failure message, or None to succeed
        self.on_call = lambda call: None  # side effects, e.g. the object slips out during a move

    def _run(self, call):
        """Record one motion call and answer like a skill does."""
        self.calls.append(call)
        message = self.fail(call)
        if message:
            return {'isdone': False, 'msg': message}
        self.on_call(call)
        return {'isdone': True, 'msg': 'ok'}

    def movej(self, node=None, arm='left', inputs=None, **params):
        return self._run(('movej', arm, inputs))

    def movel(self, node=None, arm='left', **params):
        pose = tuple(round(float(params[k]), 4) for k in ('x', 'y', 'z', 'rx', 'ry', 'rz'))
        return self._run(('movel', arm, pose))

    def grip(self, node=None, arm='left', inputs=None, **params):
        result = self._run(('grip', arm, inputs))
        if inputs == 'open' and result['isdone']:
            self.gripper[arm] = OPEN_RAD
        if inputs == 'close':  # the fingers move even when the command is reported as not reaching its goal
            self.gripper[arm] = self.close_stops_at
        return result

    def arm_pose(self, node=None, arm='left', **params):
        self.calls.append(('arm_pose', arm))
        return {'isdone': True, 'msg': 'ok', 'pose': [0.5, 0.2, 0.9] + self.orientation}

    def joint_state(self):
        self.calls.append(('joints',))
        return {'gripper_l_joint1': self.gripper['left'], 'gripper_r_joint1': self.gripper['right']}

    def scene_info(self, node=None, **params):
        self.calls.append(('find',))
        return {'isdone': True, 'msg': 'scene fake', 'scene': 'fake',
                'items': {name: {'mass_kg': 0.1, 'pos': list(pos)} for name, pos in self.items.items()}}

    def primitives(self):
        return SimpleNamespace(movej=self.movej, movel=self.movel, grip=self.grip, arm_pose=self.arm_pose,
                               joint_state=self.joint_state)

    @property
    def motions(self):
        """Only the calls that move something."""
        return [c for c in self.calls if c[0] in ('movej', 'movel', 'grip')]

    def install(self, test):
        """Route the skills to this fake for the duration of one test, with an empty held-object memory."""
        for patcher in (mock.patch.object(pick_module, '_primitives', self.primitives),
                        mock.patch.object(find_module, 'scene_info', self.scene_info),
                        mock.patch.dict(pick_module._held, clear=True)):
            patcher.start()
            test.addCleanup(patcher.stop)
        return self
