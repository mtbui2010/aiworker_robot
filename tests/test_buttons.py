"""The default dashboard buttons: every plan is read by robot_agent's own parser and names real parameters."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import importlib
import inspect
import json
import tempfile
import unittest
from pathlib import Path

from fake_motion_server import FakeMotionTest

from aiworker_robot import site
from aiworker_robot.configs.skills_config import SKILL_CONFIGS

CONFIGS = Path(__file__).resolve().parents[1] / 'aiworker_robot' / 'configs' / 'common'
SCENE_SKILLS = {'find', 'pick', 'place'}  # they need a scene, so only their arguments are checked
try:
    from robot_agent.core.plan_skill import parse_inputs, plan_lines
except ImportError:  # system python has no robot_agent: the plan tests skip
    plan_lines = None


def load(name):
    return json.loads((CONFIGS / name).read_text())


def skill_of(name):
    module, func = SKILL_CONFIGS[name]
    return getattr(importlib.import_module(module), func)


class ButtonFiles(unittest.TestCase):
    def test_ids_are_unique_and_every_group_exists(self):
        buttons, groups = load('buttons.json'), {g['id'] for g in load('button_groups.json')}
        self.assertEqual(len({b['id'] for b in buttons}), len(buttons))
        self.assertEqual({b['group'] for b in buttons}, groups)

    def test_a_new_run_folder_gets_the_default_buttons(self):
        with tempfile.TemporaryDirectory() as run_dir:
            common = site.write_site(run_dir, kind='http') / 'common'
            for name in ('buttons.json', 'button_groups.json'):
                self.assertEqual(json.loads((common / name).read_text()), load(name))

    def test_buttons_edited_on_the_dashboard_are_kept(self):
        with tempfile.TemporaryDirectory() as run_dir:
            common = site.write_site(run_dir, kind='http') / 'common'
            (common / 'buttons.json').write_text('[]')
            site.write_site(run_dir, kind='http')
            self.assertEqual((common / 'buttons.json').read_text(), '[]')


@unittest.skipUnless(plan_lines, 'needs robot_agent (python of env sym)')
class ButtonPlans(FakeMotionTest):
    def test_every_button_runs_the_way_it_is_written(self):
        for button in load('buttons.json'):
            steps = plan_lines(button['plan'])
            self.assertEqual(len(steps), len(button['plan'].split('\n')), button)
            for _, group in steps:
                for name, args in group:
                    self.check_step(button['label'], name, parse_inputs(args), args)

    def check_step(self, label, name, params, args):
        what = (label, name, args)
        self.assertIn(name, SKILL_CONFIGS, what)
        if '=' in args:  # not read as one long `inputs` string
            self.assertNotEqual(params, {'inputs': args}, what)
        if name in SCENE_SKILLS:
            named = inspect.signature(skill_of(name)).parameters
            self.assertTrue(set(params) <= set(named), what)
            return
        out = skill_of(name)(None, **params)  # a direct call refuses unknown names
        self.assertTrue(out['isdone'], (what, out))


if __name__ == '__main__':
    unittest.main()
