"""find tilts the head down before it looks (head only), unless told not to; Stop and e-stop are respected."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fake_arm import FakeArm  # noqa: E402
from fake_detector import FakeDetector  # noqa: E402

from aiworker_robot.skills import find as find_module  # noqa: E402
from aiworker_robot.skills.find import find  # noqa: E402


class HeadCase(unittest.TestCase):
    def setUp(self):
        self.events = []  # ('moveh', params) and ('shot',) in the order they happened
        self.moveh_answer = {'isdone': True, 'msg': 'moveh done'}
        self.detector = FakeDetector().install(self)
        self.robot = FakeArm().install(self)
        head = types.SimpleNamespace(moveh=self.moveh)
        for patcher in (mock.patch.dict(sys.modules, {'aiworker_robot.skills.head': head}),
                        mock.patch.object(find_module._vision, 'rgbd_shot', self.shot),
                        mock.patch.dict(os.environ, AIWORKER_SCENE_URL='http://127.0.0.1:1')):  # never a real sim
            patcher.start()
            self.addCleanup(patcher.stop)

    def moveh(self, node=None, **params):
        self.events.append(('moveh', params))
        return self.moveh_answer

    def shot(self, node=None, camera='head_cam'):
        self.events.append(('shot',))
        return {'isdone': False, 'msg': 'no picture in this test'}

    def test_the_head_goes_down_before_the_picture_and_nothing_else_moves(self):
        find(inputs='cube')
        self.assertEqual(self.events, [('moveh', {'ry': 35}), ('shot',)])
        self.assertEqual(self.robot.calls, [])  # no arm, grip or lift

    def test_the_tilt_is_robot_data(self):
        self.detector.thresholds['look_head_ry'] = 'down'
        find(inputs='cube')
        self.assertEqual(self.events[0], ('moveh', {'ry': 'down'}))

    def test_without_a_declared_tilt_the_head_is_left_alone(self):
        del self.detector.thresholds['look_head_ry']
        find(inputs='cube')
        self.assertEqual(self.events, [('shot',)])

    def test_look_down_false_leaves_the_head_alone_also_as_text(self):
        for off in (False, 'false', 'no', '0'):
            self.events.clear()
            find(inputs='cube', look_down=off)
            self.assertEqual(self.events, [('shot',)], off)

    def test_another_camera_does_not_move_the_head(self):
        find(inputs='cube', camera='wrist_l_cam')
        self.assertEqual(self.events, [('shot',)])

    def test_a_refused_head_move_ends_find_with_its_code_and_no_picture(self):
        for code in ('estop', 'cancelled'):
            self.events.clear()
            self.moveh_answer = {'isdone': False, 'msg': 'moveh failed: not sent', 'code': code}
            out = find(inputs='cube')
            self.assertEqual((out['isdone'], out['code']), (False, code), out)
            self.assertIn('not sent', out['msg'])
            self.assertEqual([event[0] for event in self.events], ['moveh'])
            self.assertEqual(self.detector.calls, [])

    def test_a_server_that_cannot_move_says_how_to_look_without_moving(self):
        self.moveh_answer = {'isdone': False, 'msg': 'moveh: unsupported', 'code': 'unsupported'}
        out = find(inputs='cube')
        self.assertFalse(out['isdone'], out)
        self.assertIn('look_down=false', out['msg'])

    def test_a_cancelled_run_does_not_move_the_head(self):
        with mock.patch.object(find_module._vision, 'cancel_requested', lambda: True):
            out = find(inputs='cube')
        self.assertEqual(out['code'], 'cancelled', out)
        self.assertEqual(self.events, [])

    def test_a_name_outside_the_table_looks_like_any_other(self):
        # changed on the owner's request (2026-12-07, find-kcare-like): "banana" used to be refused before the head
        # moved; it is free text now, so the head goes down and a picture is taken
        find(inputs='banana')
        self.assertEqual(self.events, [('moveh', {'ry': 35}), ('shot',)])

    def test_the_sim_truth_answer_moves_nothing(self):
        self.detector.declared = False
        find(inputs='cube')
        self.assertEqual(self.events, [])


if __name__ == '__main__':
    unittest.main()
