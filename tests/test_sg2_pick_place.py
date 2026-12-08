"""find, pick and place on the SG2 in MuJoCo: the real service on MujocoLink, real physics, the very skills of the dashboard.

Job B2. The camera shots go through the service's GET /rgbd; the detector is a stand-in whose boxes come from a segmentation render
(tests/sg2_vision.py), so the shared grounded-sam server is not used. The physics runs in real time: each pick takes minutes.
Needs the sim python (mujoco), robot_agent and the robot model; skipped without them.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import math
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

if sg2_sim_buttons.READY:
    from fake_detector import FakeDetector  # noqa: E402
    from sg2_vision import BODIES, position, put, segmentation_detector  # noqa: E402

    from aiworker_robot.skills.find import find  # noqa: E402
    from aiworker_robot.skills.pick import pick, place  # noqa: E402

FIND_LIMIT_M = 0.03  # find must give each item within 3 cm of where the scene has it
LIFT_MIN_M = 0.05  # a pick must raise the item more than 5 cm
PLACE_LIMIT_M = 0.04  # a place must put the item within 4 cm of the target
LEFT_SPOT = (0.68, 0.32, 0.74)  # the dashboard's `place left spot` button: where the CENTRE of a cube ends up
OUT_OF_REACH_BLOCK = (0.90, 0.30)  # past the left arm's reach (the pick refused at 0.90 and picked at the scene's 0.82; sim, assumed)


def button(button_id):
    """A button of the SG2 set by its id (the Stop and the open-gripper buttons here)."""
    return next(item for item in sg2_sim_buttons.real_buttons() if item['id'] == button_id)


def distance(a, b):
    return math.dist(a[:2], b[:2])  # on the bench: x and y


@unittest.skipUnless(sg2_sim_buttons.READY and HAVE_ROBOT_AGENT, 'needs the sim python (mujoco), robot_agent and the robot model')
class SceneTasksOnTheSg2Sim(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sim = sg2_sim_buttons.SimService()
        cls.addClassCleanup(cls.sim.close)

    def setUp(self):
        self.sim.reset('ready', armed=True)  # the world is back as it started, the robot at ready and armed
        self.world = self.sim.world
        FakeDetector(segmentation_detector(self.world)).install(self)  # a running robot's `detector` card, by construction right

    def finger(self, arm='left'):
        return self.sim.joints()['gripper_%s_joint1' % arm[0]]

    # ----- find -----
    def test_find_tilts_the_head_down_and_gives_every_item_within_three_centimetres(self):
        before = self.sim.joints()['head_joint1']
        out = find(inputs='cube,cylinder,block')
        self.assertTrue(out['isdone'], out)
        self.assertGreater(self.sim.joints()['head_joint1'], before + 0.4)  # the head looked down by itself (35 deg = 0.61 rad)
        self.assertEqual(out['camera'], 'head_cam')  # and it says which camera looked (the head's; the real robot has depth at the wrists only)
        for name, body in BODIES.items():
            with self.subTest(item=name):
                entry = out['ins'][name]
                self.assertEqual((entry['source'], entry['body']), ('vision', body))  # seen through /rgbd, not read from the scene
                self.assertLess(distance(entry['loc_3d'], position(self.world, body)), FIND_LIMIT_M)
                self.assertAlmostEqual(entry['loc_3d'][2], position(self.world, body)[2], delta=FIND_LIMIT_M)

    def test_find_of_an_item_that_is_not_there_says_so_clearly(self):
        out = find(inputs='banana')
        self.assertFalse(out['isdone'])
        self.assertIn('banana', out['msg'])
        self.assertIn('not found', out['msg'])

    def test_pick_of_an_item_that_is_not_there_fails_before_anything_moves(self):
        start = self.sim.joints()
        out = pick(inputs='banana')
        self.assertFalse(out['isdone'])
        self.assertIn('banana', out['msg'])
        end = self.sim.joints()
        for joint in ('arm_l_joint4', 'arm_r_joint4', 'lift_joint', 'gripper_l_joint1'):
            self.assertAlmostEqual(end[joint], start[joint], delta=0.02, msg=joint)  # only the head looked

    # ----- pick -----
    def pick_and_check(self, name, body):
        start = position(self.world, body)[2]
        out = pick(inputs=name)
        self.assertTrue(out['isdone'], out)
        self.assertEqual((out['object'], out['arm']), (body, 'left'))
        time.sleep(4.0)  # still held a few seconds later: a loose grip let the cube slide out within 4 s
        rise = position(self.world, body)[2] - start
        self.assertGreater(rise, LIFT_MIN_M, out)
        return out

    def test_pick_lifts_the_cube(self):
        self.pick_and_check('cube', 'pick_cube')

    def test_pick_lifts_the_cylinder(self):
        self.pick_and_check('cylinder', 'pick_cylinder')

    def test_pick_lifts_the_0_6_kg_block_from_where_the_scene_spawns_it(self):
        """Job BLK (was a known-limit test: the block was not lifted). The mass is the BG2's 0.6 kg and the spawn is the BG2's (0.82, 0.30); what
        changed is the pad centre (profile `grip_centre_in_tool_m` 0.0), which also moved the left arm's reach past x 0.82."""
        self.assertAlmostEqual(self.world.items()['pick_block']['mass_kg'], 0.6, places=3)
        self.pick_and_check('block', 'pick_block')

    def test_the_block_put_past_the_reach_of_the_left_arm_is_refused_and_pick_says_so(self):
        put(self.world, 'pick_block', *OUT_OF_REACH_BLOCK)
        time.sleep(1.0)  # at rest
        before = position(self.world, 'pick_block')
        out = pick(inputs='block')
        self.assertFalse(out['isdone'])
        self.assertIn('cannot reach', out['msg'])
        self.assertLess(math.dist(position(self.world, 'pick_block'), before), 0.002)  # nothing touched it (it rests, within a hair)
        self.assertLess(self.finger(), 0.1)  # the hand is open again

    # ----- place -----
    def test_place_puts_the_picked_cube_within_four_centimetres_of_the_target_and_lets_go(self):
        self.pick_and_check('cube', 'pick_cube')
        out = place(inputs='%g,%g,%g' % LEFT_SPOT)
        self.assertTrue(out['isdone'], out)
        time.sleep(1.5)  # it settles on the bench
        end = position(self.world, 'pick_cube')
        self.assertLess(distance(end, LEFT_SPOT), PLACE_LIMIT_M)
        self.assertAlmostEqual(end[2], LEFT_SPOT[2], delta=0.015)  # standing on the bench, not in the air
        self.assertLess(self.finger(), 0.1)  # open

    def test_place_puts_the_picked_block_within_four_centimetres_of_the_target_and_lets_go(self):
        self.pick_and_check('block', 'pick_block')
        spot = LEFT_SPOT[:2] + (0.77,)  # the block's centre stands 5 cm above the bench top when it rests on its base
        out = place(inputs='%g,%g,%g' % spot)
        self.assertTrue(out['isdone'], out)
        time.sleep(1.5)  # it settles on the bench
        end = position(self.world, 'pick_block')
        self.assertLess(distance(end, spot), PLACE_LIMIT_M)
        self.assertAlmostEqual(end[2], spot[2], delta=0.015)  # standing on the bench, not in the air
        self.assertLess(self.finger(), 0.1)  # open

    # ----- a refusal in the middle -----
    def start_pick(self):
        result = {}
        thread = threading.Thread(target=lambda: result.update(out=pick(inputs='cube')), daemon=True)
        thread.start()
        return thread, result

    def assert_ends_cleanly_and_holds_still(self, thread, result, why):
        thread.join(120)
        self.assertFalse(thread.is_alive(), 'pick did not end after %s' % why)
        self.assertFalse(result['out']['isdone'], result)
        before = self.sim.joints()
        time.sleep(1.0)
        after = self.sim.joints()
        for joint, value in before.items():
            self.assertAlmostEqual(after[joint], value, delta=0.01, msg='%s moved after %s' % (joint, why))  # nothing more is commanded
        return result['out']

    def test_stop_in_the_middle_of_a_pick_ends_it_and_nothing_moves_after(self):
        thread, result = self.start_pick()
        time.sleep(8.0)  # the arms are on their way to the stance
        done, _ = self.sim.press(button('safety_stop'))
        self.assertTrue(done)
        out = self.assert_ends_cleanly_and_holds_still(thread, result, 'Stop')
        self.assertIn(out['code'], ('cancelled', 'stopped'), out)
        self.assertLess(self.finger(), 0.1)  # the hand never closed on anything
        self.assertLess(distance(position(self.world, 'pick_cube'), (0.68, 0.22)), 0.01)  # the cube was not touched

    def test_disarm_in_the_middle_of_a_pick_ends_it_and_nothing_moves_after(self):
        thread, result = self.start_pick()
        time.sleep(8.0)
        self.sim.api.disarm()
        out = self.assert_ends_cleanly_and_holds_still(thread, result, 'disarm')
        self.assertIn('disarmed', out['msg'], out)

    def test_an_emergency_stop_in_the_middle_of_a_pick_ends_it_and_nothing_moves_after(self):
        thread, result = self.start_pick()
        time.sleep(8.0)
        self.sim.api.estop()  # the robot's own e-stop (the latch of the service), as the dashboard's would
        try:
            out = self.assert_ends_cleanly_and_holds_still(thread, result, 'the e-stop')
            self.assertIn('estop', out['code'] + out['msg'].lower(), out)
        finally:
            self.sim.api.clear_estop()

    def test_stop_while_the_cube_is_in_the_hand_leaves_it_held_and_open_lets_it_go(self):
        self.pick_and_check('cube', 'pick_cube')
        result = {}
        thread = threading.Thread(target=lambda: result.update(out=place(inputs='%g,%g,%g' % LEFT_SPOT)), daemon=True)
        thread.start()
        time.sleep(3.0)  # on the way to the spot
        done, _ = self.sim.press(button('safety_stop'))
        self.assertTrue(done)
        self.assert_ends_cleanly_and_holds_still(thread, result, 'Stop while carrying')
        self.assertGreater(position(self.world, 'pick_cube')[2], 0.80)  # still in the hand: a stop does not drop things
        released, _ = self.sim.press(button('l_open'))  # the operator lets it go
        self.assertTrue(released)
        time.sleep(1.5)
        self.assertLess(position(self.world, 'pick_cube')[2], 0.76)  # on the bench again


if __name__ == '__main__':
    unittest.main()
