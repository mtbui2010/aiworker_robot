"""The skills and the robot pack hooks against the REAL service (AiworkerService over robot_body's FakeDriver).

This is the wire contract end to end, without mujoco: codes come from the service, over-limit is rejected, the
emergency stop reaches the service and is said by the next skill.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helper next to the tests, also under -m unittest
import test_motion_provider as fakes  # noqa: E402  (the fake robot; it also sets the import paths)
from body_needed import needs_body  # noqa: E402

from aiworker_robot.skills.arm import movej, movel  # noqa: E402
from aiworker_robot.skills.grip import grip  # noqa: E402
from aiworker_robot.skills.head import moveh  # noqa: E402
from aiworker_robot.skills.lift import lift  # noqa: E402


class World:
    """The scene routes are not used here."""

    name, robot = 'none', 'ffw_bg2'

    def sim_time(self):
        return 0.0


@needs_body
class SkillsOnTheRealService(unittest.TestCase):
    def setUp(self):
        from aiworker_robot.service import AiworkerService
        provider, self.driver = fakes.provider(self)
        service = AiworkerService(provider.api, World(), provider)
        service.start()
        self.addCleanup(service.close)
        patch = mock.patch.dict(os.environ, {'AIWORKER_SCENE_URL': 'http://127.0.0.1:%d' % service.port})
        patch.start()
        self.addCleanup(patch.stop)

    def assert_code(self, result, status, code):
        self.assertEqual((result['isdone'], result.get('status'), result.get('code')), (False, status, code), result)

    def test_a_move_a_line_and_a_grip_succeed(self):
        for result in (movej(None, r0=10), lift(None, inputs=-0.1), moveh(None, inputs='down'),
                       movel(None, dz=0.05), grip(None, inputs='close')):
            self.assertTrue(result['isdone'], result)

    def test_over_limit_is_rejected_for_arm_lift_head_and_gripper_and_nothing_moves(self):
        for result in (movej(None, r1=-30), lift(None, inputs=-0.9), moveh(None, ry=90), grip(None, inputs=500)):
            self.assert_code(result, 'rejected', 'unreachable')
        self.assertEqual(self.driver.sent, {})

    def test_a_blocked_joint_and_a_stalled_one_say_so(self):
        from robot_body.unified.fake import Fault
        self.driver.inject(Fault.BLOCKED, 'lift_joint', 0.05)
        self.assert_code(lift(None, inputs=-0.2), 'aborted', 'blocked')
        self.driver.inject(Fault.STALLED, 'head_joint1')
        self.assert_code(moveh(None, ry=30), 'timeout', 'timeout')

    def test_a_close_on_something_is_done_and_marked_blocked(self):
        from robot_body.unified.fake import Fault
        self.driver.inject(Fault.BLOCKED, 'left', 0.05)
        result = grip(None, inputs='close')
        self.assertEqual((result['isdone'], result['blocked']), (True, True), result)

    def test_the_pack_hooks_latch_and_clear_the_services_emergency_stop(self):
        from aiworker_robot.configs.adapter import Adapter
        adapter = Adapter()
        self.assertTrue(adapter.estop(node=None)['isdone'])
        self.assert_code(lift(None, inputs=-0.1), 'estopped', 'estop')
        self.assertTrue(adapter.estop_clear(node=None)['isdone'])
        self.assertTrue(lift(None, inputs=-0.1)['isdone'])

    def test_the_pack_says_what_the_body_provides(self):
        from aiworker_robot.configs.adapter import Adapter
        body = Adapter().body_capabilities()
        self.assertEqual((body['backend'], body['provides'], body['unsupported']),
                         ('fake', ['joints', 'gripper', 'camera'], []))


@needs_body
class HooksWithoutAService(unittest.TestCase):
    def test_an_unreachable_service_is_a_failure_not_a_crash(self):
        from aiworker_robot.configs.adapter import Adapter
        with mock.patch.dict(os.environ, {'AIWORKER_SCENE_URL': 'http://127.0.0.1:1'}):
            adapter = Adapter()
            for result in (adapter.estop(), adapter.estop_clear()):
                self.assertEqual((result['isdone'], result['code']), (False, 'hw_fault'), result)
                self.assertIn('not reachable', result['msg'])
            self.assertEqual(adapter.body_capabilities(), {})


class ManifestCodes(unittest.TestCase):
    def test_every_motion_skill_declares_the_codes_the_service_can_give(self):
        import yaml
        skills = yaml.safe_load((fakes.ROOT / 'aiworker_robot' / 'configs' / 'manifest.yaml').read_text())['skills']
        by_name = {skill['name']: skill['errors'] for skill in skills}
        for name in ('movej', 'movel', 'movet', 'grip', 'lift', 'dlift', 'moveh', 'init_arm', 'pick', 'place'):
            self.assertLessEqual({'unreachable', 'blocked', 'hw_fault', 'timeout', 'software'},
                                 set(by_name[name]), name)


if __name__ == '__main__':
    unittest.main()
