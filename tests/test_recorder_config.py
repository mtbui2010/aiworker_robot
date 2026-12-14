"""RECORDER group of the SG2: the dashboard's Record button (robot_agent /recorder) needs it, else the API answers 404.

Episodes go to the vla_data folder next to the repos; no teleop function is named, so Record only records (the pedal follow of robot_teleop
drives the robot, as before); the prompt templates give a sentence from the words the operator types.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import importlib
import os
import unittest
from unittest import mock

from aiworker_robot.configs import tasks


def reload_tasks(profile):
    with mock.patch.dict(os.environ, {'AIWORKER_PROFILE': profile}):
        return importlib.reload(tasks)


class RecorderConfigTest(unittest.TestCase):
    def tearDown(self):
        importlib.reload(tasks)  # back to the default profile for the other tests

    def test_the_sg2_recorder_writes_to_the_writable_nas_mount(self):
        # the container mounts /workdir read-only (the relative ../vla_data cannot be written); /nas is aiworker_data on the PC, writable
        rec = reload_tasks('ffw_sg2').RECORDER
        self.assertEqual(rec['data_dir'], '/nas/vla_data')

    def test_record_switches_leader_follow_off_and_on_with_the_recording(self):
        # owner's decision 2026-12-14: Record starts (after Go to) and stops the leader follow, like the spacemouse path does
        self.assertEqual(reload_tasks('ffw_sg2').RECORDER['teleop'], 'leader_follow')

    def test_the_bg2_has_no_recorder(self):
        self.assertEqual(reload_tasks('ffw_bg2').RECORDER, {})

    def test_a_prompt_is_made_from_the_typed_words(self):
        from robot_agent.core import prompts
        spec = reload_tasks('ffw_sg2').RECORDER['prompts']
        values = {'action': 'put', 'target_object': 'bottle', 'destination_object': 'bin'}
        sentence = prompts.generate(spec, values)
        self.assertIn('bottle', sentence)
        self.assertIn('bin', sentence)

    def test_the_prompt_fields_start_with_the_action(self):
        self.assertEqual(reload_tasks('ffw_sg2').RECORDER['prompts']['fields'][0], 'action')


if __name__ == '__main__':
    unittest.main()
