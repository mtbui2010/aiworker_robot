"""The run log of `vla_bin`: the observed frames and state, the policy's target and what was sent, to see why a run went badly."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import csv
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from aiworker_robot.skills import _vla_log as log_
from aiworker_robot.skills import vla_bin

try:
    import cv2  # noqa: F401
    HAS_CV2 = True
except ImportError:
    HAS_CV2 = False

FRAMES = {'head': np.zeros((48, 84, 3), np.uint8), 'wrist_l': np.zeros((64, 48, 3), np.uint8), 'wrist_r': np.zeros((64, 48, 3), np.uint8)}


class RunLog(unittest.TestCase):
    def test_every_step_is_a_row_with_target_state_and_sent(self):
        with tempfile.TemporaryDirectory() as folder:
            run = log_.RunLog(folder)
            run.observed({}, np.arange(16, dtype=np.float32))
            run.acted(np.full(16, 0.5), np.arange(16, dtype=np.float32), np.full(16, 0.4))
            run.acted(np.full(16, 0.6), np.arange(16, dtype=np.float32), None)  # a step that was not sent
            run.close()
            rows = list(csv.DictReader(open(Path(folder) / 'steps.csv')))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]['target_arm_l_joint1'], '0.5')
        self.assertEqual(rows[0]['state_arm_l_joint2'], '1.0')
        self.assertEqual(rows[0]['sent_arm_l_joint1'], '0.4')
        self.assertEqual(rows[1]['sent_arm_l_joint1'], '')
        self.assertGreaterEqual(float(rows[1]['t_s']), float(rows[0]['t_s']))

    @unittest.skipUnless(HAS_CV2, 'cv2 not installed here')
    def test_each_observation_saves_its_frames_as_jpeg_files(self):
        with tempfile.TemporaryDirectory() as folder:
            run = log_.RunLog(folder)
            run.observed(FRAMES, np.zeros(16, np.float32))
            run.observed(FRAMES, np.zeros(16, np.float32))
            run.close()
            names = sorted(p.name for p in (Path(folder) / 'images').glob('*.jpg'))
        self.assertEqual(names, ['0000_head.jpg', '0000_wrist_l.jpg', '0000_wrist_r.jpg',
                                 '0001_head.jpg', '0001_wrist_l.jpg', '0001_wrist_r.jpg'])

    def test_the_folder_comes_from_the_environment_and_each_run_has_its_own(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict('os.environ', {'VLA_BIN_LOG_DIR': folder}):
            first = log_.from_environment('real')
            second = log_.from_environment('dry')
            first.close()
            second.close()
            self.assertNotEqual(first.folder, second.folder)
            self.assertTrue(str(first.folder).startswith(folder))

    def test_without_the_variable_there_is_no_log(self):
        with mock.patch.dict('os.environ', {}, clear=True):
            self.assertIsNone(log_.from_environment('real'))


class InTheSkill(unittest.TestCase):
    def test_a_run_writes_one_row_per_action_and_closes_the_log(self):
        from test_vla_bin import run  # the skill with a fake server and a fake robot
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict('os.environ', {'VLA_BIN_LOG_DIR': folder}):
            result, _, _ = run()
            runs = list(Path(folder).iterdir())
            self.assertEqual(len(runs), 1)
            rows = list(csv.DictReader(open(runs[0] / 'steps.csv')))
        self.assertTrue(result['isdone'], result['msg'])
        self.assertEqual(len(rows), result['sent'])
        self.assertNotEqual(rows[0]['sent_arm_l_joint1'], '')
        self.assertIn('log', result)

    def test_a_dry_run_logs_what_it_would_not_send(self):
        from test_vla_bin import run
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict('os.environ', {'VLA_BIN_LOG_DIR': folder}):
            run(execute=False)
            runs = list(Path(folder).iterdir())
            rows = list(csv.DictReader(open(runs[0] / 'steps.csv')))
        self.assertTrue(rows)
        self.assertEqual(rows[0]['sent_arm_l_joint1'], '')
        self.assertNotEqual(rows[0]['target_arm_l_joint1'], '')


if __name__ == '__main__':
    unittest.main()
