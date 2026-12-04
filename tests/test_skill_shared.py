"""The AI Worker on robot_body.skill (robot_body docs/api_contract.md): codes, W2, H5."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helpers next to the tests, also under -m unittest
import skill_golden as golden  # noqa: E402
from fake_arm import CLOSED_RAD, HOLD_RAD, FakeArm  # noqa: E402

try:
    import robot_agent  # noqa: F401
    import robot_body.skill  # noqa: F401
    READY = True
except ImportError:
    if os.environ.get('REQUIRE_ROBOT_BODY') == '1':
        raise
    READY = False

# a command may always be answered with these, so no manifest has to list them
PLATFORM_CODES = {'estop', 'busy', 'unsupported', 'cancelled'}
CUBE = {'pick_cube': [0.68, 0.22, 0.74], 'pick_block': [0.82, 0.3, 0.77]}


def declared(skill):
    from aiworker_robot.configs.adapter import Adapter
    return {s.name: {c.value for c in s.errors} for s in Adapter().manifest.skills}[skill]


@unittest.skipUnless(READY, 'needs robot_agent and robot_body')
class OneClient(unittest.TestCase):
    def test_the_client_the_wrapper_and_the_hooks_are_robot_bodys(self):
        from robot_body.skill import client, hooks, wrapper

        from aiworker_robot.configs.adapter import Adapter
        from aiworker_robot.skills import _common, _motion_client
        self.assertTrue(issubclass(_motion_client.MotionClient, client.ServiceClient))
        self.assertIs(_motion_client.MotionError, client.ServiceError)
        self.assertIs(_common.skill, wrapper.skill)
        self.assertIsInstance(Adapter(), hooks.RobotHooks)


@unittest.skipUnless(READY, 'needs robot_agent and robot_body')
class FailureCodes(unittest.TestCase):
    def test_every_recorded_failure_code_is_listed_in_the_manifest(self):
        for name, case in golden.CASES.items():
            module, skill = case[0].split('.')
            # rgbd_shot is find's client of GET /rgbd, not a plan step: no manifest lists it (api_contract.md R11)
            if module == 'adapter' or skill == 'rgbd_shot':
                continue
            with self.subTest(case=name):
                code = golden.run_case(name)['answer']['code']
                self.assertIn(code, declared(skill) | PLATFORM_CODES | {''})

    def check(self, result, code, skill):
        self.assertEqual((result['ok'], result['code']), (False, code), result)
        self.assertIn(code, declared(skill))

    def arm(self):
        patcher = mock.patch('time.sleep')  # pick's hold check
        patcher.start()
        self.addCleanup(patcher.stop)
        return FakeArm(CUBE).install(self)

    def test_an_object_lost_on_the_way_is_dropped(self):
        from aiworker_robot.skills.pick import place
        robot = self.arm()
        robot.gripper['left'] = HOLD_RAD

        def slip(call):
            if call[0] == 'movel':
                robot.gripper['left'] = CLOSED_RAD

        robot.on_call = slip
        self.check(place(inputs='0.6,0.2,0.8'), 'dropped', 'place')

    def test_an_object_that_stays_in_the_gripper_is_a_grasp_failure(self):
        from aiworker_robot.skills.pick import place
        robot = self.arm()
        robot.gripper['left'] = HOLD_RAD
        robot.on_call = lambda call: robot.gripper.update(left=HOLD_RAD)
        self.check(place(inputs='0.6,0.2,0.8'), 'grasp_failed', 'place')

    def test_two_full_hands_need_a_choice(self):
        from aiworker_robot.skills.pick import place
        robot = self.arm()
        robot.gripper.update(left=HOLD_RAD, right=HOLD_RAD)
        self.check(place(inputs='0.6,0.2,0.8'), 'software', 'place')

    def test_a_refused_way_there_keeps_the_motions_code(self):
        from aiworker_robot.skills.pick import pick
        robot = self.arm()
        robot._run = lambda call: ({'isdone': False, 'msg': 'no', 'code': 'unreachable'}
                                   if call[0] == 'movel' else {'isdone': True, 'msg': 'ok'})
        self.check(pick(inputs='cube', arm='left'), 'unreachable', 'pick')

    def test_find_says_hw_fault_when_the_scene_server_is_down(self):
        from aiworker_robot.skills.find import find
        with mock.patch.dict(os.environ, {'AIWORKER_SCENE_URL': golden.dead_url()}):
            self.check(find(inputs='cube'), 'hw_fault', 'find')


@unittest.skipUnless(READY, 'needs robot_agent and robot_body')
class MisspeltAndHealth(unittest.TestCase):
    def test_place_refuses_a_misspelt_parameter_before_anything_moves(self):
        from aiworker_robot.skills.pick import place
        robot = FakeArm(CUBE).install(self)
        out = place(inputs='0.6,0.2,0.8', aproach=0.2)
        self.assertEqual((out['ok'], out['code'], robot.calls), (False, 'software', []), out)

    def test_the_namemap_health_says_when_the_service_is_down(self):
        from aiworker_robot.configs.adapter import Adapter
        with mock.patch.dict(os.environ, {'AIWORKER_SCENE_URL': golden.dead_url()}):
            said = Adapter().namemap.health(None)
        self.assertIs(said['ok'], False)
        self.assertIn('not reachable', said['error'])


if __name__ == '__main__':
    unittest.main()
