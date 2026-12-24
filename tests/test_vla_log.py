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
            result, _, _ = run(require_done=False)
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


class Choice(unittest.TestCase):
    """The `log` argument: off unless asked (True, a folder, or the environment variable of the agent)."""

    def test_not_given_and_no_variable_is_off(self):
        with mock.patch.dict('os.environ', {}, clear=True):
            self.assertIsNone(log_.open_log(None, 'real'))

    def test_false_is_off_even_with_the_variable(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict('os.environ', {'VLA_BIN_LOG_DIR': folder}):
            self.assertIsNone(log_.open_log(False, 'real'))
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_a_folder_is_used_as_given(self):
        with tempfile.TemporaryDirectory() as folder:
            run = log_.open_log(folder, 'real')
            run.close()
            self.assertEqual(run.folder.parent, Path(folder))

    def test_true_uses_the_variable_else_the_folder_next_to_the_repo(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict('os.environ', {'VLA_BIN_LOG_DIR': folder}):
            run = log_.open_log(True, 'real')
            run.close()
            self.assertEqual(run.folder.parent, Path(folder))
        repo = Path(log_.__file__).resolve().parents[2]
        self.assertEqual(log_.DEFAULT_DIR, repo.parent / 'vla_bin_runs')

    def test_a_folder_that_cannot_be_written_is_an_error_that_names_it_and_the_alternative(self):
        with mock.patch.object(log_, 'RunLog', side_effect=PermissionError('read-only')), \
                self.assertRaises(log_.LogError) as caught:
            log_.open_log('/nowhere/x', 'real')
        self.assertIn('/nowhere/x', str(caught.exception))
        self.assertIn('log=', str(caught.exception))

    def test_text_that_means_a_switch_is_not_a_folder(self):
        for word, want in (('true', True), ('false', False), ('yes', True), ('no', False), ('1', True), ('0', False)):
            self.assertIs(log_.parse_choice(word), want)
        self.assertEqual(log_.parse_choice('/nas/x'), '/nas/x')
        self.assertIsNone(log_.parse_choice(None))


class Arguments(unittest.TestCase):
    def test_log_true_in_a_folder_that_cannot_be_written_refuses_before_the_robot_moves(self):
        from test_vla_bin import FakeIO, run
        io = FakeIO()
        with mock.patch.object(log_, 'RunLog', side_effect=PermissionError('read-only')):
            result, _, _ = run(io=io, log='/nowhere/x')
        self.assertFalse(result['isdone'])
        self.assertIn('/nowhere/x', result['msg'])
        self.assertEqual(io.sent, [])
        self.assertEqual(io.holds, 0)

    def test_log_with_a_folder_writes_that_folder(self):
        from test_vla_bin import run
        with tempfile.TemporaryDirectory() as folder:
            result, _, _ = run(log=folder, require_done=False)
            runs = list(Path(folder).iterdir())
        self.assertTrue(result['isdone'], result['msg'])
        self.assertEqual(len(runs), 1)

    def test_still_goes_to_the_tracker(self):
        from test_vla_bin import run
        with mock.patch.object(vla_bin, 'DoneTracker') as tracker:
            tracker.return_value.push.return_value = ''
            run(still=3.5)
        self.assertEqual(tracker.call_args.kwargs['still_seconds'], 3.5)

    def test_a_bad_still_is_refused(self):
        from test_vla_bin import run
        for bad in (0, -1, 31, 'long'):
            result, _, io = run(still=bad)
            self.assertFalse(result['isdone'], repr(bad))
            self.assertEqual(io.sent, [])


class EndReason(unittest.TestCase):
    """end.txt in the run folder says why the run ended, also when it was cut short."""

    def end_of(self, folder):
        (run_folder,) = Path(folder).iterdir()
        return (run_folder / 'end.txt').read_text()

    def test_a_run_that_reaches_its_end_says_so(self):
        from test_vla_bin import run
        with tempfile.TemporaryDirectory() as folder:
            run(log=folder, seconds=1, stop=False)
            self.assertIn('time limit', self.end_of(folder))

    def test_an_emergency_stop_leaves_the_message(self):
        from test_vla_bin import FakeIO, run

        def stopped(action):
            raise RuntimeError('the robot does not take commands now: emergency stop')

        io = FakeIO()
        io.send = stopped
        with tempfile.TemporaryDirectory() as folder:
            result, _, _ = run(io=io, log=folder)
            self.assertIn('emergency stop', self.end_of(folder))
        self.assertFalse(result['isdone'])


if __name__ == '__main__':
    unittest.main()
