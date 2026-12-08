"""The Link contract (aiworker_robot/real/link.py), checked on FakeLink and on MujocoLink with ONE suite.

FakeLink is the robot in memory the service tests use; MujocoLink is the SG2 in MuJoCo (aiworker_robot/real/mujoco_link.py).
Both must end a goal the same way: succeeded at the last point, canceled and holding where it is, aborted when the robot
cannot get there, rejected when the controller refuses the goal. What only MujocoLink does (timing, the cameras' world,
the fingers, the welded base) is tested in the classes below the contract. MujocoLink needs the sim python (mujoco, the
robot model of sim/third_party); without them its classes skip, like the other sim tests.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import sys
import time
import unittest
from pathlib import Path

os.environ.setdefault('MUJOCO_GL', 'egl')  # headless rendering; set before mujoco is imported
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'sim' / 'scripts'))  # scene_loader

from aiworker_robot.real.link import FakeLink, LinkError, TrajectoryPoint
from aiworker_robot.real.profile import load_real_profile

try:
    import mujoco  # noqa: F401
    import scene_loader
    READY = scene_loader.models_available()
except ImportError:  # the system python has no mujoco
    READY = False

PROFILE = load_real_profile('ffw_sg2')  # the real profile file, as it is
ARM = 'arm_l_controller'
MOVER = 'arm_l_joint1'  # a joint that moves freely in the zero pose
SLOW_S = 3.0  # a move this long is still running when a test looks at it


def move(joint, value, seconds):
    return [TrajectoryPoint({joint: value}, seconds)]


class LinkContract:
    """The tests of a link; a subclass makes the link and says how to hold, block and refuse a goal."""

    def make_link(self):
        raise NotImplementedError

    def hold(self, link):
        """Make the next goals stay open until they are cancelled (a FakeLink needs to be told)."""

    def block(self, link):
        """Return (joint, target) of a move that the robot cannot finish."""
        raise NotImplementedError

    def refuse(self, link):
        """Return the Goal of a trajectory that the controller refuses."""
        raise NotImplementedError

    def setUp(self):
        self.link = self.make_link()
        self.link.open()
        self.addCleanup(self.link.close)

    def test_open_and_close_twice_are_fine(self):
        self.link.open()
        self.link.close()
        self.link.close()
        self.link.open()  # a closed link can be asked again; the cleanup closes it once more

    def test_an_open_link_is_connected_and_has_a_fresh_sample_of_every_joint(self):
        self.assertTrue(self.link.connected())
        sample = self.link.sample()
        self.assertEqual(set(sample.positions), set(PROFILE.joint_names()))
        self.assertLess(self.link.now() - sample.stamp, 0.5)

    def test_the_clock_does_not_go_back(self):
        first = self.link.now()
        time.sleep(0.01)
        self.assertGreater(self.link.now(), first)

    def test_a_move_succeeds_and_the_robot_is_at_the_last_point(self):
        goal = self.link.send_trajectory(ARM, [MOVER], move(MOVER, 0.1, 0.6))
        outcome = goal.wait(10)
        self.assertEqual(outcome.status, 'succeeded', outcome)
        self.assertAlmostEqual(self.link.sample().positions[MOVER], 0.1, delta=0.01)

    def test_a_goal_in_flight_has_no_outcome_yet(self):
        self.hold(self.link)
        goal = self.link.send_trajectory(ARM, [MOVER], move(MOVER, 0.3, SLOW_S))
        self.assertIsNone(goal.wait(0.05))

    def test_a_cancel_ends_the_goal_and_the_joint_holds_where_it_is(self):
        self.hold(self.link)
        goal = self.link.send_trajectory(ARM, [MOVER], move(MOVER, 0.3, SLOW_S))
        time.sleep(0.4)
        goal.cancel()
        self.assertEqual(goal.wait(2).status, 'canceled')
        held = self.link.sample().positions[MOVER]
        time.sleep(0.4)
        self.assertAlmostEqual(self.link.sample().positions[MOVER], held, delta=0.005)
        self.assertLess(held, 0.25)  # it never got to the target

    def test_cancel_all_cancels_every_goal_on_every_controller(self):
        self.hold(self.link)
        left = self.link.send_trajectory(ARM, [MOVER], move(MOVER, 0.3, SLOW_S))
        head = self.link.send_trajectory('head_controller', ['head_joint1'], move('head_joint1', 0.2, SLOW_S))
        self.link.cancel_all()
        self.assertEqual(left.wait(2).status, 'canceled')
        self.assertEqual(head.wait(2).status, 'canceled')

    def test_a_robot_that_cannot_get_there_aborts_the_goal(self):
        joint, target = self.block(self.link)
        controller = PROFILE.controller_of(joint)
        goal = self.link.send_trajectory(controller, [joint], move(joint, target, 0.6))
        outcome = goal.wait(15)
        self.assertEqual(outcome.status, 'aborted', outcome)
        self.assertGreater(abs(self.link.sample().positions[joint] - target), 0.001)

    def test_a_goal_the_controller_refuses_is_rejected(self):
        outcome = self.refuse(self.link).wait(5)
        self.assertEqual(outcome.status, 'rejected', outcome)


class FakeLinkContract(LinkContract, unittest.TestCase):
    def make_link(self):
        return FakeLink(PROFILE.joint_names())

    def hold(self, link):
        link.mode = 'hold'

    def block(self, link):
        link.blocked['lift_joint'] = -0.4
        return 'lift_joint', -0.5

    def refuse(self, link):
        link.mode = 'reject'
        return link.send_trajectory(ARM, [MOVER], move(MOVER, 0.1, 0.6))


@unittest.skipUnless(READY, 'needs the sim python (mujoco) and sim/scripts/fetch_models.sh to have run')
class MujocoLinkContract(LinkContract, unittest.TestCase):
    def make_link(self):
        from aiworker_robot.real.mujoco_link import MujocoLink
        return MujocoLink(PROFILE)

    def block(self, link):
        return 'lift_joint', -0.5  # the hands meet the base on the way down (measured: it stops at about -0.48)

    def refuse(self, link):
        # the head joint is not one of the left arm controller's joints: the controller refuses the goal
        return link.send_trajectory(ARM, ['head_joint1'], move('head_joint1', 0.1, 0.6))


@unittest.skipUnless(READY, 'needs the sim python (mujoco) and sim/scripts/fetch_models.sh to have run')
class MujocoLinkOnly(unittest.TestCase):
    """What only the sim link has to get right."""

    @classmethod
    def setUpClass(cls):
        from aiworker_robot.real.mujoco_link import MujocoLink
        cls.make = staticmethod(lambda **kwargs: MujocoLink(PROFILE, **kwargs))

    def opened(self, **kwargs):
        link = self.make(**kwargs)
        link.open()
        self.addCleanup(link.close)
        return link

    def test_a_link_that_is_not_open_refuses_to_send(self):
        link = self.make()
        self.assertFalse(link.connected())
        self.assertIsNone(link.sample())
        with self.assertRaises(LinkError):
            link.send_trajectory(ARM, [MOVER], move(MOVER, 0.1, 0.6))

    def test_it_starts_in_the_profile_ready_pose(self):
        link = self.opened()
        ready = PROFILE.poses['ready']
        sample = link.sample().positions
        self.assertTrue(ready)
        for joint, value in ready.items():
            self.assertAlmostEqual(sample[joint], value, delta=0.01, msg=joint)

    def test_the_trajectory_is_followed_in_time_not_jumped_to(self):
        link = self.opened()
        goal = link.send_trajectory(ARM, [MOVER], [TrajectoryPoint({MOVER: 0.2}, 1.0), TrajectoryPoint({MOVER: 0.0}, 2.0)])
        time.sleep(0.5)  # about half way to the first point
        halfway = link.sample().positions[MOVER]
        self.assertGreater(halfway, 0.04)
        self.assertLess(halfway, 0.16)
        self.assertEqual(goal.wait(10).status, 'succeeded')
        self.assertAlmostEqual(link.sample().positions[MOVER], 0.0, delta=0.01)  # it went on to the last point

    def test_a_goal_succeeds_only_once_the_joint_has_settled_at_the_target(self):
        link = self.opened()
        goal = link.send_trajectory('head_controller', ['head_joint1'], move('head_joint1', 0.1, 0.6))
        self.assertEqual(goal.wait(10).status, 'succeeded')
        arrived = link.sample().positions['head_joint1']
        self.assertAlmostEqual(arrived, 0.1, delta=0.004)  # not merely inside the 0.01 tolerance on the way in
        time.sleep(0.3)
        self.assertAlmostEqual(link.sample().positions['head_joint1'], arrived, delta=0.002)

    def test_an_unknown_controller_or_a_bad_trajectory_is_a_link_error(self):
        link = self.opened()
        with self.assertRaises(LinkError):
            link.send_trajectory('no_such_controller', [MOVER], move(MOVER, 0.1, 0.6))
        with self.assertRaises(LinkError):
            link.send_trajectory(ARM, [MOVER], [TrajectoryPoint({MOVER: 0.1}, 0.0)])
        with self.assertRaises(LinkError):
            link.send_trajectory(ARM, [MOVER], [TrajectoryPoint({MOVER: 0.1}, 1.0), TrajectoryPoint({MOVER: 0.2}, 0.5)])

    def test_a_newer_goal_on_the_same_joint_cancels_the_older_one(self):
        link = self.opened()
        old = link.send_trajectory(ARM, [MOVER], move(MOVER, 0.3, SLOW_S))
        new = link.send_trajectory(ARM, [MOVER], move(MOVER, 0.0, 0.6))
        self.assertEqual(old.wait(2).status, 'canceled')
        self.assertEqual(new.wait(10).status, 'succeeded')

    def test_the_fingers_are_not_driven_while_the_profile_does_not_state_open_and_closed(self):
        from dataclasses import replace

        from aiworker_robot.real.mujoco_link import MujocoLink
        # the SG2 profile now states the angles (assumed, P2): a profile that does not has no gripper map
        self.assertEqual(sorted(PROFILE.grippers), ['left', 'right'])
        link = MujocoLink(replace(PROFILE, grippers={}))
        link.open()
        self.addCleanup(link.close)
        with self.assertRaises(LinkError) as caught:
            link.send_trajectory(ARM, ['gripper_l_joint1'], move('gripper_l_joint1', 0.5, 0.6))
        self.assertIn('unsupported', str(caught.exception))

    def test_the_fingers_move_when_the_profile_states_the_angles(self):
        from dataclasses import replace

        from aiworker_robot.real.mujoco_link import MujocoLink
        from aiworker_robot.real.profile import GripperMap
        stated = replace(PROFILE, grippers={'left': GripperMap('gripper_l_joint1', 0.0, 107.6, 0.0, 1.1)})
        link = MujocoLink(stated)
        link.open()
        self.addCleanup(link.close)
        goal = link.send_trajectory(ARM, ['gripper_l_joint1'], move('gripper_l_joint1', 0.6, 1.0))
        self.assertEqual(goal.wait(10).status, 'succeeded')
        self.assertAlmostEqual(link.sample().positions['gripper_l_joint1'], 0.6, delta=0.02)

    def test_a_dead_physics_thread_is_a_link_that_is_down(self):
        link = self.opened()
        link.close()
        self.assertFalse(link.connected())

    def test_it_exposes_the_world_for_the_scene_routes_and_a_fake_link_does_not(self):
        link = self.opened()
        self.assertIsNotNone(link.sim_world())
        self.assertIsNone(FakeLink(['a']).sim_world())


if __name__ == '__main__':
    unittest.main()
