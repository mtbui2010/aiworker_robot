"""The API of the SG2 sim reads the SG2's profile (job B2).

The skills take poses, finger angles and grasp data from the profile AIWORKER_PROFILE names, the BG2's when it is not set. The
SG2 sim's API got only ROBOT=ffw_sg2, so a dashboard press of `pick ready` would have moved to the BG2's pose: run_scene.sh now
gives the API AIWORKER_PROFILE=ffw_sg2 for the SG2 (and nothing for any other robot, whose command stays as it was).
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import unittest
from pathlib import Path

SCRIPT = (Path(__file__).resolve().parents[1] / 'sim' / 'scripts' / 'run_scene.sh').read_text()


class ApiProfileOfTheSg2Sim(unittest.TestCase):
    def api_function(self):
        """The text of start_api()."""
        return SCRIPT.split('start_api() {', 1)[1].split('\n}\n', 1)[0]

    def test_the_sg2_api_is_given_the_sg2_profile(self):
        body = self.api_function()
        # D1: the line is `case "$ROBOT" in ffw_sg2|ffw_bg2) profile_env=(AIWORKER_PROFILE=$ROBOT)`: each robot gets its own profile
        self.assertIn('case "$ROBOT" in ffw_sg2|ffw_bg2) profile_env=(AIWORKER_PROFILE=$ROBOT) ;; esac', body)
        self.assertIn('"${profile_env[@]}"', body)  # handed to the API's command

    def test_no_other_robot_gets_a_profile_variable_from_the_script(self):
        body = self.api_function()
        self.assertEqual(body.count('AIWORKER_PROFILE'), 2)  # the comment's mention and the SG2 line; no unconditional export
        self.assertIn('local profile_env=();', body)  # empty unless the SG2 line runs


if __name__ == '__main__':
    unittest.main()
