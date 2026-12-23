"""The SG2 has ONE button set, for the real robot and for the SG2 in the sim (buttons.json, button_groups.json).

It is the BG2 sim's motion buttons with the same sizes (the skills split a long move into clipped steps now) plus the
Safety group; the scene tasks (find, pick, place) are not in it (the SG2 sim folder adds them, job B2). The BG2 sim keeps buttons.json as it was.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import json
import tempfile
import unittest
from pathlib import Path

from aiworker_robot import site

CONFIGS = Path(__file__).resolve().parents[1] / 'aiworker_robot' / 'configs' / 'common'


def load(name):
    return json.loads((CONFIGS / name).read_text())


class Sg2ButtonSet(unittest.TestCase):
    def setUp(self):
        self.buttons = {button['id']: button for button in load('buttons.json')}
        self.groups = [group['id'] for group in load('button_groups.json')]

    def test_the_groups_are_ready_base_head_lift_two_arms_and_grip(self):  # the safety buttons are in ready since 2026-12-21
        self.assertEqual(self.groups, ['ready', 'base', 'head', 'lift', 'arm_l', 'arm_r', 'grip'])

    def test_the_ready_group_has_init_pick_ready_and_work_ready(self):
        ready = [button['id'] for button in self.buttons.values() if button['group'] == 'ready']
        self.assertEqual(ready, ['init', 'pick_ready', 'work_ready'])
        self.assertEqual(self.buttons['init']['plan'], 'init_arm::')
        self.assertEqual(self.buttons['work_ready']['plan'], 'movej::inputs="work_ready", arm="left"\n'
                                                              'movej::inputs="work_ready", arm="right"')

    def test_the_four_grip_buttons_open_and_close_each_gripper(self):
        grip = {button['id']: button['plan'] for button in self.buttons.values() if button['group'] == 'grip'}
        self.assertEqual(grip, {'l_open': 'grip::inputs="open", arm="left"', 'l_close': 'grip::inputs="close", arm="left"',
                                'r_open': 'grip::inputs="open", arm="right"', 'r_close': 'grip::inputs="close", arm="right"',
                                'grip_state': 'grip_state::'})   # grip_state: the read-only state button added with lift_state and head_state

    def test_every_motion_button_of_the_bg2_sim_is_there_with_the_same_label_and_size(self):
        for sim in load('buttons.json'):
            if sim['group'] == 'task':
                continue
            with self.subTest(button=sim['id']):
                self.assertEqual(self.buttons[sim['id']], sim)  # the nudges are the sim's sizes again

    def test_nothing_else_is_there_but_the_safety_buttons_and_work_ready(self):
        sim = {button['id'] for button in load('buttons.json') if button['group'] != 'task'}
        base = {'base_forward', 'base_back', 'base_left', 'base_right', 'base_turn_left', 'base_turn_right', 'base_stop'}
        self.assertEqual(set(self.buttons) - sim,
                         {'work_ready', 'lift_state', 'head_state', 'grip_state', 'safety_arm', 'safety_disarm', 'safety_stop', 'safety_status'} | base)  # + BA1's base group

    def test_no_scene_task_is_offered_and_every_group_has_a_button(self):
        plans = ' '.join(button['plan'] for button in self.buttons.values())
        for scene_skill in ('find::', 'pick::', 'place::'):
            self.assertNotIn(scene_skill, plans)
        self.assertEqual({button['group'] for button in self.buttons.values()}, set(self.groups))

    def test_the_ready_group_is_first_and_keeps_the_safety_warning(self):
        first = load('button_groups.json')[0]
        self.assertEqual(first['id'], 'ready')
        self.assertIn('one at a time', first['name'])
        self.assertEqual({button['group'] for button in self.buttons.values() if button['id'].startswith('safety_')}, {'ready'})

    def test_the_bg2_sim_set_is_unchanged(self):
        sim = load('buttons.json')
        self.assertEqual(len(sim), 41)
        self.assertEqual([group['id'] for group in load('button_groups.json')],
                         ['ready', 'head', 'lift', 'arm_l', 'arm_r', 'grip', 'task'])
        self.assertNotIn('safety', {button['group'] for button in sim})


class SeedingByRobot(unittest.TestCase):
    """site.py seeds the dashboard of a NEW run folder: the SG2 set for the real robot and the SG2 sim, the BG2 set for the BG2."""

    def seeded(self, env):
        with tempfile.TemporaryDirectory() as run_dir:
            common = site.write_site(run_dir, kind='http', env=env) / 'common'
            return (json.loads((common / 'buttons.json').read_text()),
                    json.loads((common / 'button_groups.json').read_text()))

    def test_the_sg2_in_the_sim_gets_the_sg2_set_and_the_scene_tasks(self):
        # job B2: the sim link has a scene to find, pick and place in; the real service has none (501), so only the sim seeds them
        tasks = [button for button in load('buttons.json') if button['group'] == 'task']
        task_group = [group for group in load('button_groups.json') if group['id'] == 'task']
        for variant in site.SG2_SIM_ROBOTS:
            with self.subTest(robot=variant):
                self.assertEqual(self.seeded({'ROBOT': variant}),
                                 (load('buttons.json') + tasks, load('button_groups.json') + task_group))

    def test_the_real_robot_gets_the_same_set(self):
        self.assertEqual(self.seeded({'AIWORKER_REAL_ROBOT': '1'}), (load('buttons.json'), load('button_groups.json')))

    def test_the_bg2_sim_gets_its_own_set(self):
        self.assertEqual(self.seeded({'ROBOT': 'ffw_bg2'}), (load('buttons.json'), load('button_groups.json')))

    def test_buttons_edited_on_the_dashboard_of_the_sg2_sim_are_kept(self):
        with tempfile.TemporaryDirectory() as run_dir:
            common = site.write_site(run_dir, kind='http', env={'ROBOT': 'ffw_sg2'}) / 'common'
            (common / 'buttons.json').write_text('[]')
            site.write_site(run_dir, kind='http', env={'ROBOT': 'ffw_sg2'})
            self.assertEqual((common / 'buttons.json').read_text(), '[]')


if __name__ == '__main__':
    unittest.main()
