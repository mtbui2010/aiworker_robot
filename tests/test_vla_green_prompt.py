"""vla_bin: the default prompt is the green-bottle one, the old prompt still works, and the 12-18 start pose is a valid start."""
import unittest

import numpy as np

from aiworker_robot.skills import vla_bin


def state_at(arms):
    """A 16-D state with the 14 arm joints `arms` (left 7, right 7) and the grippers open."""
    state = np.zeros(len(vla_bin.NAMES))
    idx = [i for i in range(len(vla_bin.NAMES)) if i not in vla_bin.GRIPPERS]
    state[idx] = arms
    return state


class GreenPromptTest(unittest.TestCase):
    def test_default_prompt_is_the_green_bottle(self):
        self.assertEqual(vla_bin.PROMPT, 'bin the green bottle')

    def test_green_and_old_prompts_are_accepted_case_and_space_tolerant(self):
        self.assertEqual(vla_bin.check_prompt('  Bin the GREEN bottle '), 'bin the green bottle')
        self.assertEqual(vla_bin.check_prompt('bin the bottle'), 'bin the bottle')

    def test_a_prompt_in_between_is_refused(self):
        with self.assertRaises(vla_bin.SkillError) as ctx:
            vla_bin.check_prompt('bin the red bottle')
        self.assertIn('bin the green bottle', str(ctx.exception))


class StartPoseTest(unittest.TestCase):
    NEW_START = vla_bin.CONFIG['start_extra'][0]['min']

    def test_the_12_18_start_pose_is_accepted(self):
        self.assertEqual(vla_bin.start_pose_problems(state_at(self.NEW_START)), [])

    def test_the_old_start_range_is_still_accepted(self):
        old = (np.array(vla_bin.CONFIG['start_min']) + np.array(vla_bin.CONFIG['start_max'])) / 2
        self.assertEqual(vla_bin.start_pose_problems(state_at(old)), [])

    def test_a_pose_near_neither_start_is_refused_with_the_old_range_text(self):
        far = np.array(self.NEW_START) + 1.0
        problems = vla_bin.start_pose_problems(state_at(far))
        self.assertTrue(problems)
        self.assertIn('a start pose has', problems[0])


if __name__ == '__main__':
    unittest.main()
