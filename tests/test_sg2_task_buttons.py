"""Job B2: the scene tasks (find, pick, place) are buttons of the SG2 SIM only, and the real service refuses them in words.

The sim link has a scene and cameras; the real service answers 501 for both (docs/real_robot.md), so the real robot's dashboard
(location sg2_yujin) keeps the button set it had, and a plan that reaches the real service anyway gets `unsupported` back.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helpers next to the tests, also under -m unittest
from real_fixture import RealServiceTest  # noqa: E402

from aiworker_robot import site  # noqa: E402
from aiworker_robot.skills.find import find  # noqa: E402
from aiworker_robot.skills.pick import pick, place  # noqa: E402

CONFIGS = Path(__file__).resolve().parents[1] / 'aiworker_robot' / 'configs'


def load(name):
    return json.loads((CONFIGS / name).read_text())


def seeded(env):
    """(buttons, groups) a NEW run folder gets for this environment."""
    with tempfile.TemporaryDirectory() as run_dir:
        common = site.write_site(run_dir, kind='http', env=env) / 'common'
        return json.loads((common / 'buttons.json').read_text()), json.loads((common / 'button_groups.json').read_text())


class SceneTaskButtons(unittest.TestCase):
    def test_the_sg2_sim_has_the_three_scene_tasks_exactly_as_the_bg2_sim_has_them(self):
        bg2 = [button for button in load('buttons.json') if button['group'] == 'task']
        self.assertEqual([button['id'] for button in bg2], ['find_cube', 'pick_cube', 'place_left'])  # the three of the BG2 sim
        buttons, groups = seeded({'ROBOT': 'ffw_sg2'})
        self.assertEqual([button for button in buttons if button['group'] == 'task'], bg2)
        self.assertEqual([group for group in groups if group['id'] == 'task'], [{'id': 'task', 'name': 'Task'}])

    def test_the_sg2_sim_keeps_every_other_button_of_the_sg2_set(self):
        buttons, groups = seeded({'ROBOT': 'ffw_sg2'})
        self.assertEqual([button for button in buttons if button['group'] != 'task'], load('buttons_real.json'))
        self.assertEqual([group for group in groups if group['id'] != 'task'], load('button_groups_real.json'))

    def test_the_real_robot_has_no_scene_task_buttons_and_its_set_is_unchanged(self):
        buttons, groups = seeded({'AIWORKER_REAL_ROBOT': '1'})
        self.assertEqual((buttons, groups), (load('buttons_real.json'), load('button_groups_real.json')))
        self.assertNotIn('task', {button['group'] for button in buttons})

    def test_the_task_plans_name_skills_the_sg2_sim_has(self):
        from aiworker_robot.configs import real_pack  # noqa: PLC0415
        manifest = real_pack.manifest_data({'ROBOT': 'ffw_sg2'})
        declared = {skill['name'] for skill in manifest['skills']}
        for button in seeded({'ROBOT': 'ffw_sg2'})[0]:
            if button['group'] == 'task':
                self.assertIn(button['plan'].split('::')[0], declared, button['id'])


class RealServiceRefusesSceneTasks(RealServiceTest):
    """The skills reach the real service (a FakeLink here) through AIWORKER_SCENE_URL, which setUp points at it."""

    def test_find_says_unsupported_and_why(self):
        out = find(inputs='cube')
        self.assertFalse(out['isdone'])
        self.assertEqual(out['code'], 'unsupported')
        self.assertIn('no scene or camera', out['msg'])

    def test_pick_says_unsupported_and_moves_nothing(self):
        out = pick(inputs='cube')
        self.assertFalse(out['isdone'])
        self.assertEqual(out['code'], 'unsupported')
        self.assertEqual(self.link.sent, [])  # no trajectory was sent

    def test_place_says_unsupported_and_moves_nothing(self):
        out = place(inputs='left bench spot')
        self.assertFalse(out['isdone'])
        self.assertEqual(self.link.sent, [])


if __name__ == '__main__':
    unittest.main()
