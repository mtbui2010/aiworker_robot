"""The SG2 dashboard's button files already exist from an earlier run: a shipped group that is missing (e.g. `base`) is added with its
buttons, and nothing of the user's is changed, renamed, reordered or removed."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import json
import tempfile
import unittest
from pathlib import Path

from aiworker_robot import site


def read(common, name):
    return json.loads((common / name).read_text())


class AddMissingShippedButtons(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.run_dir = Path(self.tmp.name)
        self.common = self.run_dir / 'configs' / 'common'
        site.seed_real_buttons(self.run_dir)  # first start: both files are written whole

    def old_files_without_base(self):
        groups = [g for g in read(self.common, 'button_groups.json') if g['id'] != 'base']
        buttons = [b for b in read(self.common, 'buttons.json') if b['group'] != 'base']
        (self.common / 'button_groups.json').write_text(json.dumps(groups))
        (self.common / 'buttons.json').write_text(json.dumps(buttons))

    def test_a_missing_shipped_group_comes_back_with_its_buttons(self):
        self.old_files_without_base()
        site.seed_real_buttons(self.run_dir)
        groups = [g['id'] for g in read(self.common, 'button_groups.json')]
        base = [b for b in read(self.common, 'buttons.json') if b['group'] == 'base']
        self.assertEqual(groups.count('base'), 1)
        self.assertEqual(len(base), 7)
        self.assertEqual(groups.index('base'), groups.index('ready') + 1)  # in the shipped place, after `ready`

    def test_nothing_of_the_users_is_changed(self):
        self.old_files_without_base()
        groups = read(self.common, 'button_groups.json')
        groups[0]['name'] = 'My own name'
        groups.append({'id': 'mine', 'name': 'Mine'})
        buttons = read(self.common, 'buttons.json')
        buttons.append({'id': 'my_button', 'label': 'x', 'plan': 'robot_stop::', 'group': 'mine'})
        buttons = [b for b in buttons if b['id'] != 'grip_state']  # a button the user deleted from a group that still exists
        (self.common / 'button_groups.json').write_text(json.dumps(groups))
        (self.common / 'buttons.json').write_text(json.dumps(buttons))
        site.seed_real_buttons(self.run_dir)
        got_groups, got_buttons = read(self.common, 'button_groups.json'), read(self.common, 'buttons.json')
        self.assertEqual(got_groups[0]['name'], 'My own name')
        self.assertIn('mine', [g['id'] for g in got_groups])
        self.assertIn('my_button', [b['id'] for b in got_buttons])
        self.assertNotIn('grip_state', [b['id'] for b in got_buttons])  # a deleted button is not brought back

    def test_a_second_start_adds_nothing_more(self):
        self.old_files_without_base()
        site.seed_real_buttons(self.run_dir)
        once = (read(self.common, 'button_groups.json'), read(self.common, 'buttons.json'))
        site.seed_real_buttons(self.run_dir)
        self.assertEqual((read(self.common, 'button_groups.json'), read(self.common, 'buttons.json')), once)

    def test_the_sg2_sim_set_is_left_alone(self):
        sim_dir = self.run_dir / 'sim'
        site.seed_real_buttons(sim_dir, scene_tasks=True)
        common = sim_dir / 'configs' / 'common'
        groups = [g for g in read(common, 'button_groups.json') if g['id'] != 'base']
        (common / 'button_groups.json').write_text(json.dumps(groups))
        site.seed_real_buttons(sim_dir, scene_tasks=True)
        self.assertEqual(read(common, 'button_groups.json'), groups)


if __name__ == '__main__':
    unittest.main()
