"""A hand holds something only when a close command stopped short on it, not because of the angle alone.

The fake motion server here also reports what each resting gripper was commanded to ("commands"), as the sim does.
"""
import unittest
from unittest import mock

import fake_motion_server
from fake_arm import FakeArm
from fake_motion_server import FakeMotionTest

from aiworker_robot.skills import _grasp
from aiworker_robot.skills import pick as pick_module
from aiworker_robot.skills._common import joint_positions
from aiworker_robot.skills._motion_client import JointState, MotionClient
from aiworker_robot.skills.init import init_arm
from aiworker_robot.skills.pick import grasp_succeed, pick, place

LEFT, RIGHT = 'gripper_l_joint1', 'gripper_r_joint1'
PARKED_50MM = 0.589   # where an empty gripper rests after grip inputs=50
CLOSE_RAD = 1.1       # the commanded target of a close
STOPPED_RAD = 0.69    # the fingers stopped on an object
CUBE = [0.68, 0.22, 0.74]


def state(position, command):
    """A joint state whose left gripper is at `position`, commanded to `command` (None = still moving)."""
    commands = {RIGHT: 0.0}
    if command is not None:
        commands[LEFT] = command
    return JointState({LEFT: position, RIGHT: 0.0}, commands)


class DecisionTest(unittest.TestCase):
    def holds(self, joint_state):
        return _grasp.holds(joint_state, 'left', _grasp.facts())

    def test_a_close_that_stopped_short_is_holding(self):
        self.assertTrue(self.holds(state(STOPPED_RAD, CLOSE_RAD)))

    def test_an_empty_hand_parked_half_open_is_not_holding(self):
        self.assertFalse(self.holds(state(PARKED_50MM, PARKED_50MM + 0.004)))

    def test_a_joint_still_settling_toward_open_is_not_holding(self):
        self.assertFalse(self.holds(state(0.24, 0.0)))  # right after startup: more closed than commanded

    def test_a_close_on_nothing_is_not_holding(self):
        self.assertFalse(self.holds(state(1.095, CLOSE_RAD)))

    def test_an_opening_that_did_not_get_there_is_not_a_grasp(self):
        self.assertFalse(self.holds(state(0.9, 0.0)))

    def test_a_gripper_a_move_is_still_using_is_not_judged(self):
        self.assertFalse(self.holds(state(STOPPED_RAD, None)))

    def test_without_reported_commands_only_the_angle_is_left(self):
        self.assertTrue(self.holds({LEFT: STOPPED_RAD}))
        self.assertFalse(self.holds({LEFT: 0.0}))


class _Handler(fake_motion_server._Handler):
    """/joint_states also says what the resting joints were commanded to."""

    def do_GET(self):
        robot = self.server.robot
        if self.path != '/joint_states' or robot.commands is None:
            return super().do_GET()
        robot.requests.append(('GET', self.path, None))
        self._reply({'joints': dict(robot.joints), 'commands': dict(robot.commands)})


class CommandedServerTest(FakeMotionTest):
    def setUp(self):
        super().setUp()
        self.server.RequestHandlerClass = _Handler
        self.robot.commands = {LEFT: 0.0, RIGHT: 0.0}

    def hand(self, position, command):
        self.robot.joints[LEFT], self.robot.commands[LEFT] = position, command


class ClientTest(CommandedServerTest):
    def test_the_joint_state_carries_the_commands(self):
        self.hand(STOPPED_RAD, CLOSE_RAD)
        got = MotionClient().joint_state()
        self.assertEqual((got[LEFT], got.commands[LEFT]), (STOPPED_RAD, CLOSE_RAD))
        self.assertEqual(joint_positions(MotionClient(), [LEFT]).commands[LEFT], CLOSE_RAD)

    def test_a_server_that_reports_none_leaves_commands_unknown(self):
        self.robot.commands = None
        self.assertIsNone(MotionClient().joint_state().commands)


class SeparateCallsTest(CommandedServerTest):
    """Nothing is remembered between calls: the evidence is read from the server each time."""

    def test_init_arm_is_not_refused_by_an_empty_hand_parked_half_open(self):
        self.hand(PARKED_50MM, PARKED_50MM)
        out = init_arm(None)
        self.assertTrue(out['isdone'], out)

    def test_init_arm_is_refused_by_a_hand_that_stopped_short(self):
        self.hand(STOPPED_RAD, CLOSE_RAD)
        out = init_arm(None)
        self.assertFalse(out['isdone'], out)
        self.assertIn('left gripper holds something', out['msg'])
        self.assertEqual(self.robot.posts('/move_joints'), [])

    def test_grasp_succeed_follows_the_command(self):
        self.hand(PARKED_50MM, PARKED_50MM)
        self.assertFalse(grasp_succeed(arm='auto')['isdone'])
        self.hand(STOPPED_RAD, CLOSE_RAD)
        self.assertTrue(grasp_succeed(arm='auto')['isdone'])


class CommandedArm(FakeArm):
    """A FakeArm that remembers what each gripper was told, and reports it with the joint state."""

    def __init__(self, items=None):
        super().__init__(items)
        self.command = {'left': 0.0, 'right': 0.0}

    def grip(self, node=None, arm='left', inputs=None, **params):
        result = super().grip(node, arm, inputs, **params)
        self.command[arm] = CLOSE_RAD if inputs == 'close' else 0.0
        return result

    def joint_state(self):
        commands = {LEFT: self.command['left'], RIGHT: self.command['right']}
        return JointState(super().joint_state(), commands)


class PickPlaceTest(unittest.TestCase):
    def setUp(self):
        self.robot = CommandedArm({'pick_cube': CUBE}).install(self)
        patcher = mock.patch.object(pick_module.time, 'sleep')
        patcher.start()
        self.addCleanup(patcher.stop)

    def park(self, position, command):
        self.robot.gripper['left'], self.robot.command['left'] = position, command

    def test_place_with_an_empty_hand_parked_at_50_mm_fails_and_moves_nothing(self):
        self.park(PARKED_50MM, PARKED_50MM)
        out = place(inputs='0.7,0.1,0.8')
        self.assertFalse(out['isdone'], out)
        self.assertIn('nothing in the gripper', out['msg'])
        self.assertEqual(self.robot.motions, [])

    def test_pick_is_not_refused_while_the_gripper_settles_after_startup(self):
        self.park(0.24, 0.0)
        out = pick(inputs='cube')
        self.assertTrue(out['isdone'], out)

    def test_pick_is_still_refused_by_a_hand_that_holds(self):
        self.park(STOPPED_RAD, CLOSE_RAD)
        out = pick(inputs='cube')
        self.assertFalse(out['isdone'], out)
        self.assertIn('occupied', out['msg'])
        self.assertEqual(self.robot.motions, [])

    def test_a_pick_then_a_place_still_work(self):
        self.assertTrue(pick(inputs='cube')['isdone'])
        out = place(inputs='0.7,0.1,0.8')
        self.assertTrue(out['isdone'], out)


if __name__ == '__main__':
    unittest.main()
