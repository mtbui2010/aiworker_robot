"""The real robot's button set offers only what the SG2 can do now, and every nudge button finishes inside one clipped step.

Run on the real service with a FakeLink (see tests/real_buttons.py): nothing here can reach a robot.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helpers next to the tests, also under -m unittest
from real_buttons import BENT, RealButtonsTest, real_buttons  # noqa: E402

try:
    import robot_agent  # noqa: F401
    HAVE_ROBOT_AGENT = True
except ImportError:  # the system python has no robot_agent: these tests skip
    HAVE_ROBOT_AGENT = False
try:
    import mujoco  # noqa: F401
    HAVE_ENGINE = True
except ImportError:  # a straight line needs the engine (env sim)
    HAVE_ENGINE = False
LIFT_MID = {'lift_joint': -0.25}  # a lift away from both ends, so that up and down are both possible
# a button that goes to a place (a pose, an end of the lift) may need several presses: it is not a nudge
GOTO_IDS = {'head_front', 'head_straight', 'lift_highest', 'lift_lowest', 'l_ready', 'r_ready'}


def steps_of(button):
    """[(skill name, {param: value})] of a button's plan, read by robot_agent's own readers."""
    from robot_agent.core.plan_skill import parse_inputs, plan_lines  # noqa: PLC0415
    return [(name, parse_inputs(args)) for _, group in plan_lines(button['plan']) for name, args in group]


@unittest.skipUnless(HAVE_ROBOT_AGENT, 'needs robot_agent (python of env sym)')
class OnlyWhatTheSg2Has(RealButtonsTest):
    def test_no_button_names_a_pose_the_profile_does_not_have(self):
        from aiworker_robot.skills import _robot_data  # noqa: PLC0415
        for button in real_buttons():
            for name, params in steps_of(button):
                pose = params.get('inputs')
                if name in ('movej', 'moveh') and isinstance(pose, str) and pose.replace('_', '').isalpha():
                    if name == 'movej':  # moveh also takes names of the head tables, which the skill checks itself
                        with self.subTest(button=button['id']):
                            _robot_data.pose(pose)  # SkillError when the profile has no such pose

    def test_no_gripper_or_init_button_until_they_have_run_green_on_the_sg2_sim(self):
        # the profile now assumes the finger angles (URDF limits); the buttons stay out until job B1 has run them on the sim
        self.assertEqual(sorted(self.profile.grippers), ['left', 'right'])
        for button in real_buttons():
            with self.subTest(button=button['id']):
                self.assertFalse({'grip', 'init_arm'} & {name for name, _ in steps_of(button)})

    def test_every_group_that_is_offered_has_a_button(self):
        import json  # noqa: PLC0415
        from real_buttons import CONFIGS  # noqa: PLC0415
        groups = {group['id'] for group in json.loads((CONFIGS / 'button_groups_real.json').read_text())}
        self.assertEqual({button['group'] for button in real_buttons()}, groups)


class NudgesCheck:
    """Every nudge button (relative size) finishes in one press: done, something moved, not more than one clipped step."""

    def test_a_nudge_finishes_inside_one_clipped_step(self):
        for button in real_buttons():
            if button['id'] in GOTO_IDS or not any(name in ('dlift', 'movel', 'movet', 'movej', 'moveh')
                                                    for name, _ in steps_of(button)):
                continue
            with self.subTest(button=button['id']):
                self.reset(armed=True)
                before = dict(self.link.positions)
                done, results = self.press(button)
                self.assertTrue(done, results)
                moved = {joint: abs(value - before[joint]) for joint, value in self.link.positions.items()
                         if abs(value - before[joint]) > 1e-9}
                self.assertTrue(moved, 'the button moved nothing')
                for joint, size in moved.items():
                    self.assertLessEqual(size, self.limit_of_step(joint) + 1e-9, joint)

    def test_the_same_nudge_twice_in_a_row_finishes_both_times(self):
        for button in real_buttons():
            if button['id'] in GOTO_IDS or not any(name in ('dlift', 'movel', 'movet', 'movej', 'moveh')
                                                    for name, _ in steps_of(button)):
                continue
            with self.subTest(button=button['id']):
                self.reset(armed=True)
                for _ in range(2):
                    done, results = self.press(button)
                    self.assertTrue(done, results)


@unittest.skipUnless(HAVE_ROBOT_AGENT and HAVE_ENGINE, 'needs robot_agent and the mujoco engine (python of env sim)')
class NudgesWithBentElbows(NudgesCheck, RealButtonsTest):
    start_from = dict(BENT, **LIFT_MID)


if __name__ == '__main__':
    unittest.main()
