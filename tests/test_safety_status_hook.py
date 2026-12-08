"""The adapter's `safety_status` hook (job FX): robot_agent reads the service's armed flag and stop count through it, so that a Disarm or a
Stop at the service switches the teleop functions off. On the real-service fake of tests/real_fixture.py; a scene server without /safety is
"not known" (an empty answer), never an error.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import json
import unittest

from real_fixture import RealServiceTest

from aiworker_robot.configs.adapter import Adapter


class SafetyStatusHook(RealServiceTest):
    def test_it_reports_armed_and_the_stop_count(self):
        adapter = Adapter()
        self.assertEqual(adapter.safety_status(node=None), {'armed': False, 'stops': 0})
        self.api.arm()
        self.assertTrue(adapter.safety_status()['armed'])
        self.api.stop()
        self.api.stop()
        self.assertEqual(adapter.safety_status()['stops'], 2)
        self.api.disarm()
        self.assertEqual(adapter.safety_status(), {'armed': False, 'stops': 2})

    def test_an_estop_shows_as_disarmed(self):
        adapter = Adapter()
        self.api.arm()
        self.api.estop()
        self.assertFalse(adapter.safety_status()['armed'])

    def test_a_service_that_does_not_answer_is_not_known(self):
        self.service.close()
        self.assertEqual(Adapter().safety_status(), {})

    def test_the_answer_is_plain_json_data(self):
        json.dumps(Adapter().safety_status())


class FollowNeedsTheRobotArmed(unittest.TestCase):
    """leader_follow publishes to the controllers, past the service's refusal of moves: its start needs an armed robot (robot_agent
    refuses it while the hook says disarmed). The leader function only reads, so it stays unmarked."""

    def test_only_the_follow_function_is_marked(self):
        from aiworker_robot.configs import tasks
        marks = {f['name']: f.get('needs_armed', False) for f in tasks.TELEOP['functions']}
        self.assertEqual(marks, {'leader': False, 'leader_follow': True})

    def test_robot_agent_reads_the_mark(self):
        from aiworker_robot.configs import tasks
        from robot_agent.core import teleop
        rows = {f['name']: f for f in teleop._functions(tasks.TELEOP)}
        self.assertTrue(rows['leader_follow'].get('needs_armed'))
        self.assertNotIn('needs_armed', rows['leader'])


class SceneServerWithoutSafety(unittest.TestCase):
    def test_a_404_is_not_known(self):
        from robot_body.skill.client import ServiceError

        class Client:
            def fetch(self, path, body=None, keys=()):
                raise ServiceError('/safety refused (404)', 404, may_have_left=False)

        class Probe(Adapter):
            def hook_client(self):
                return Client()
        self.assertEqual(Probe().safety_status(), {})


if __name__ == '__main__':
    unittest.main()
