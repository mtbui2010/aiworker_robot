"""place releases at the height the object really hangs at (the grasp is not always where pick aimed)."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import unittest
from unittest import mock

from fake_arm import FakeArm

from aiworker_robot.skills import _grasp
from aiworker_robot.skills import pick as pick_module
from aiworker_robot.skills.pick import pick, place

BOX = 'pick_blue_box_1'  # its grasp point is its centre (nominal hang 0)
TOOL_Z = 0.9             # what the fake's arm_pose reports


class Hang(unittest.TestCase):
    def setUp(self):
        self.robot = FakeArm({BOX: [0.68, -0.05, 0.755]}).install(self)
        patcher = mock.patch.object(pick_module.time, 'sleep')  # pick's hold check
        patcher.start()
        self.addCleanup(patcher.stop)

    def release_height(self, box_z_after_lift):
        """Pick, with find seeing the box at that height afterwards, then place; returns the release height."""
        def follow(call):
            if call[0] == 'movel' and ('grip', 'right', 'close') in self.robot.calls:
                self.robot.items[BOX] = [0.68, -0.05, box_z_after_lift]

        self.robot.on_call = follow
        self.assertTrue(pick(inputs=BOX)['isdone'])
        self.robot.on_call = lambda call: None
        del self.robot.calls[:]
        self.assertTrue(place(inputs='0.68,-0.17,0.755')['isdone'])
        heights = [c[2][2] for c in self.robot.calls if c[0] == 'movel']
        return heights[1]  # above, DOWN, back up

    def test_an_object_that_hangs_low_is_released_that_much_higher(self):
        clearance = _grasp.facts()['clearance_m']
        self.assertAlmostEqual(self.release_height(TOOL_Z - 0.025), 0.755 + 0.025 + clearance, places=4)

    def test_a_reading_far_from_the_aimed_grasp_is_ignored(self):
        clearance = _grasp.facts()['clearance_m']
        self.assertAlmostEqual(self.release_height(0.755), 0.755 + clearance, places=4)


if __name__ == '__main__':
    unittest.main()
