"""The real robot's button set offers only what the SG2 can do now, and every nudge button finishes inside one clipped step.

Run on the real service with a FakeLink (see tests/real_buttons.py): nothing here can reach a robot.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helpers next to the tests, also under -m unittest
from real_buttons import BENT, RealButtonsTest, moves_joints, real_buttons  # noqa: E402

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
# buttons that go to a place the SG2 starts at already (head at 0, grippers open): done, nothing to move
ALREADY_THERE = {'head_front', 'head_straight', 'l_open', 'r_open'}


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

    def test_the_gripper_and_init_buttons_are_offered_now_that_they_run_green_on_the_sg2_sim(self):
        # the profile assumes the finger angles (URDF limits); job B1 ran the grip and init buttons on the SG2 sim (docs/sg2_buttons.md)
        self.assertEqual(sorted(self.profile.grippers), ['left', 'right'])
        used = {name for button in real_buttons() for name, _ in steps_of(button)}
        self.assertTrue({'grip', 'init_arm'} <= used, used)

    def test_every_group_that_is_offered_has_a_button(self):
        import json  # noqa: PLC0415
        from real_buttons import CONFIGS  # noqa: PLC0415
        groups = {group['id'] for group in json.loads((CONFIGS / 'button_groups_real.json').read_text())}
        self.assertEqual({button['group'] for button in real_buttons()}, groups)


class NudgesCheck:
    """Every motion button finishes in one press (the skills split a long move into clipped steps): done, something
    moved, and no single command to the link is more than one clipped step."""

    def test_a_motion_button_finishes_in_one_press_in_clipped_steps(self):
        for button in real_buttons():
            if not moves_joints(button) or button['group'] == 'base':  # the base moves no joint (BA1: own tests)
                continue
            with self.subTest(button=button['id']):
                self.reset(armed=True)
                before = dict(self.link.positions)
                done, results = self.press(button)
                self.assertTrue(done, results)
                if button['id'] not in ALREADY_THERE:
                    self.assertTrue(any(abs(value - before[joint]) > 1e-9 for joint, value in self.link.positions.items()),
                                    'the button moved nothing')
                self.assert_every_command_inside_the_clip(before, button['id'])

    def test_the_same_button_twice_in_a_row_finishes_or_says_the_target_is_out_of_reach(self):
        for button in real_buttons():
            if not moves_joints(button) or button['group'] == 'base':  # the base moves no joint (BA1: own tests)
                continue
            with self.subTest(button=button['id']):
                self.reset(armed=True)
                done, results = self.press(button)
                self.assertTrue(done, results)
                done, results = self.press(button)  # twice 5 cm can leave the reach of an arm: the service says so, nothing else
                self.assertTrue(done or 'unreachable' in ' '.join(str(r.get('msg')) for r in results), results)


@unittest.skipUnless(HAVE_ROBOT_AGENT and HAVE_ENGINE, 'needs robot_agent and the mujoco engine (python of env sim)')
class NudgesWithBentElbows(NudgesCheck, RealButtonsTest):
    start_from = dict(BENT, **LIFT_MID)


if __name__ == '__main__':
    unittest.main()
