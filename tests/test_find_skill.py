"""find: object positions from the scene server (simulation ground truth)."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import unittest
from unittest import mock

from fake_arm import FakeArm

from aiworker_robot.skills import find as find_module
from aiworker_robot.skills.find import find


class FindTest(unittest.TestCase):
    def setUp(self):
        self.robot = FakeArm({'pick_cube': [0.68, 0.22, 0.74], 'pick_block': [0.82, 0.3, 0.77]}).install(self)

    def test_reports_position_pose_body_and_where_the_answer_came_from(self):
        out = find(inputs='pick_cube')
        self.assertTrue(out['isdone'], out)
        self.assertEqual(out['ins']['pick_cube'],
                         {'loc_3d': [0.68, 0.22, 0.74], 'pose_3d': [0.68, 0.22, 0.74, 0.0, 0.0, 0.0],
                          'body': 'pick_cube', 'source': 'sim_ground_truth'})

    def test_short_name_and_comma_list_keep_the_asked_names_as_keys(self):
        out = find(inputs=' cube , block ', camera='head_cam')
        self.assertTrue(out['isdone'], out)
        self.assertEqual({k: v['body'] for k, v in out['ins'].items()}, {'cube': 'pick_cube', 'block': 'pick_block'})

    def test_absent_object_fails_and_names_what_the_scene_has(self):
        out = find(inputs='cube,banana')
        self.assertFalse(out['isdone'])
        self.assertIn('banana', out['msg'])
        self.assertIn('not found', out['msg'])
        self.assertIn('pick_block', out['msg'])
        self.assertEqual(list(out['ins']), ['cube'])  # what was found is still reported

    def test_no_object_name_fails_without_reading_the_scene(self):
        for inputs in (None, '', ' , '):
            self.assertFalse(find(inputs=inputs)['isdone'], inputs)
        self.assertEqual(self.robot.calls, [])

    def test_scene_server_failure_is_passed_on(self):
        down = {'isdone': False, 'msg': 'scene server not reachable at http://x: refused'}
        with mock.patch.object(find_module, 'scene_info', lambda node=None: down):
            out = find(inputs='cube')
        self.assertFalse(out['isdone'])
        self.assertIn('not reachable', out['msg'])

    def test_broken_scene_reply_is_a_failure_not_a_crash(self):
        broken = {'isdone': True, 'msg': 'ok', 'items': {'pick_cube': {}}}  # no position
        with mock.patch.object(find_module, 'scene_info', lambda node=None: broken):
            out = find(inputs='cube')
        self.assertFalse(out['isdone'])
        self.assertIn('KeyError', out['msg'])


if __name__ == '__main__':
    unittest.main()
