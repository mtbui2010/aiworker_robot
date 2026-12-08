"""The SG2 buttons on the SG2 in MuJoCo (the real service on MujocoLink, real physics), through robot_agent's plan runner.

A representative set; the whole table of every button from four starting states is `python tests/sg2_sim_buttons.py` and
docs/sg2_buttons.md. The physics runs in real time, so these take a while. Skipped without the sim python and the robot model.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import sys
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helpers next to the tests, also under -m unittest
import sg2_sim_buttons  # noqa: E402

try:
    import robot_agent  # noqa: F401
    HAVE_ROBOT_AGENT = True
except ImportError:  # the system python has no robot_agent
    HAVE_ROBOT_AGENT = False

NEAR = 0.04  # rad, m: "at the pose" for a joint of a physical arm that settled


def button(button_id):
    return next(item for item in sg2_sim_buttons.real_buttons() if item['id'] == button_id)


@unittest.skipUnless(sg2_sim_buttons.READY and HAVE_ROBOT_AGENT, 'needs the sim python (mujoco), robot_agent and the robot model')
class ButtonsOnTheSg2Sim(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sim = sg2_sim_buttons.SimService()
        cls.addClassCleanup(cls.sim.close)

    def press(self, button_id, pose='ready', armed=True):
        self.sim.reset(pose, armed)
        return self.sim.press(button(button_id))

    def assert_pose(self, pose, arm_prefixes=('arm_l_', 'arm_r_')):
        reached = self.sim.joints()
        for joint, value in self.sim.profile.poses[pose].items():
            if joint.startswith(arm_prefixes):
                self.assertAlmostEqual(reached[joint], value, delta=NEAR, msg=joint)

    def test_a_motion_button_is_refused_while_disarmed_and_nothing_moves(self):
        self.sim.reset('ready', armed=False)
        before = self.sim.joints()
        done, results = self.sim.press(button('head_down'))
        self.assertFalse(done)
        self.assertIn('disarmed', results[-1]['msg'])
        self.assertAlmostEqual(self.sim.joints()['head_joint1'], before['head_joint1'], delta=0.005)

    def test_pick_ready_and_work_ready_reach_their_poses_with_both_arms(self):
        for button_id, pose in (('pick_ready', 'pick_ready'), ('work_ready', 'work_ready')):
            with self.subTest(button=button_id):
                done, results = self.press(button_id)
                self.assertTrue(done, results)
                self.assert_pose(pose)

    def test_init_from_work_ready_comes_back_to_ready_with_the_grippers_open(self):
        done, results = self.press('init', pose='work_ready')
        self.assertTrue(done, results)
        self.assert_pose('ready')
        self.assertLess(self.sim.joints()['gripper_l_joint1'], NEAR)  # open = 0 rad

    def test_the_gripper_buttons_close_and_open_the_fingers(self):
        done, results = self.press('l_close')
        self.assertTrue(done, results)
        self.assertGreater(self.sim.joints()['gripper_l_joint1'], 1.0)  # closed = 1.1 rad
        done, results = self.sim.press(button('l_open'))
        self.assertTrue(done, results)
        self.assertLess(self.sim.joints()['gripper_l_joint1'], NEAR)

    def test_the_head_and_lift_buttons_go_to_the_sims_sizes(self):
        done, results = self.press('head_down')  # 30 degrees = 0.52 rad, five clipped steps
        self.assertTrue(done, results)
        self.assertAlmostEqual(self.sim.joints()['head_joint1'], 0.5236, delta=NEAR)
        done, results = self.press('lift_down')  # 5 cm
        self.assertTrue(done, results)
        self.assertAlmostEqual(self.sim.joints()['lift_joint'], -0.05, delta=0.01)

    def test_the_lift_at_its_top_cannot_go_further_up_and_says_why(self):
        done, results = self.press('lift_up')  # the SG2's lift starts at its top (0 m)
        self.assertFalse(done)
        self.assertIn('outside', results[-1]['msg'])  # the service's own reason: past the limit

    def test_a_straight_line_goes_there_from_pick_ready(self):
        self.sim.reset('pick_ready', armed=True)
        before = self.sim.tool_poses()['left']
        done, results = self.sim.press(button('l_up'))  # 5 cm up in the base frame
        self.assertTrue(done, results)
        self.assertAlmostEqual(self.sim.tool_poses()['left'][2] - before[2], 0.05, delta=0.012)

    def test_the_stop_button_in_the_middle_of_a_pose_move_stops_the_sequence_and_the_arm_holds(self):
        self.sim.reset('ready', armed=True)
        box = {}
        mover = threading.Thread(target=lambda: box.update(out=self.sim.press(button('pick_ready'))), daemon=True)
        mover.start()
        time.sleep(2.0)  # several steps are done
        stopped, _ = self.sim.press(button('safety_stop'))
        mover.join(60)
        self.assertTrue(stopped)
        done, results = box['out']
        self.assertFalse(done, results)
        self.assertFalse(mover.is_alive())  # no step follows the stop
        held = self.sim.joints()['arm_l_joint4']
        time.sleep(0.5)
        self.assertAlmostEqual(self.sim.joints()['arm_l_joint4'], held, delta=0.01)
        self.assertGreater(abs(held), 0.0)  # it did start

    def test_disarm_in_the_middle_of_a_pose_move_stops_it(self):
        self.sim.reset('ready', armed=True)
        box = {}
        mover = threading.Thread(target=lambda: box.update(out=self.sim.press(button('pick_ready'))), daemon=True)
        mover.start()
        time.sleep(2.0)  # several steps are done
        self.sim.api.disarm()
        mover.join(60)
        done, results = box['out']
        self.assertFalse(done, results)
        held = self.sim.joints()['arm_l_joint4']
        time.sleep(0.5)
        self.assertAlmostEqual(self.sim.joints()['arm_l_joint4'], held, delta=0.01)  # the arm holds where it stopped
        self.assertGreater(abs(held), 0.0)  # it did start


if __name__ == '__main__':
    unittest.main()
