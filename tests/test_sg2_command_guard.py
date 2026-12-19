"""The SG2 service refuses a lead command whose target self-collides in the shadow (robot_body's common command guard).

A shadow service (Sg2ShadowHooks on the SG2 scene, ephemeral loopback port, this process only) answers the RealApi that
ROBOT_BODY_SHADOW_URL points at it. Golden facts of the live SG2 run: `lift_joint` -0.25 puts base_link into gripper_l_l2 and
gripper_r_r2, -0.20 is clear. Without the variable nothing changes. Nothing here starts a robot or a process.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import json
import os
import tempfile
import unittest
import urllib.request
from unittest import mock

import real_fixture
from test_shadow_hooks import BODY, MODELS, Stand

if BODY:
    from aiworker_robot.real.__main__ import build, parse_args
    from aiworker_robot.real.shadow_hooks import shadow_service_class

URL_KEY = 'ROBOT_BODY_SHADOW_URL'
ALL_ZERO = {'lift_joint': 0.0, 'head_joint1': 0.0, 'head_joint2': 0.0,
            **{'arm_%s_joint%d' % (side, i): 0.0 for side in 'lr' for i in range(1, 8)}}


@unittest.skipUnless(MODELS, 'the ROBOTIS model files are missing (sim/scripts/fetch_models.sh): the SG2 model is not tested')
class Sg2CommandGuard(real_fixture.RealServiceTest):
    config = {'step_m': 1.0}  # a whole -0.25 m is one step: the guard sees the target as asked

    @classmethod
    def setUpClass(cls):
        from aiworker_robot.real.mujoco_world import MujocoWorld
        cls.world = MujocoWorld('sg2/workbench_pick_place', real_fixture.real_profile().poses.get('ready', {}))

    def setUp(self):
        super().setUp()
        self.assertTrue(self.api.arm()['success'])
        shadow = shadow_service_class(Stand(self.world, self.profile.grippers), {'ROBOT_BODY_SHADOW': '1'})
        self.shadow = shadow(self.api, '127.0.0.1', 0)  # a shadow of its own, over the same fake robot service
        self.shadow.start()
        self.addCleanup(self.shadow.close)
        self.shadow_url = 'http://127.0.0.1:%d' % self.shadow.port
        self.follow(ALL_ZERO)  # the follower of a live run posts the real pose: the arms hang down

    def follow(self, joints):
        """POST the real robot's joints to the shadow, as robot_body's follower does."""
        request = urllib.request.Request(self.shadow_url + '/shadow/state', json.dumps({'joints': joints}).encode(),
                                         {'Content-Type': 'application/json'})
        urllib.request.urlopen(request, timeout=5).close()

    def lift(self, value):
        return self.api.command('joints', 'move', {'targets': {'lift_joint': value}})

    def guard_from(self, environ):
        from robot_body.shadow.hooks import guard_from_env
        self.api.command_guard = guard_from_env(environ)

    def test_a_colliding_lift_is_refused_naming_the_bodies(self):
        self.guard_from({URL_KEY: self.shadow_url})
        result = self.lift(-0.25)
        self.assertEqual((result.status, result.code), ('rejected', 'unreachable'))
        self.assertIn('self-collision in the shadow sim', result.msg)
        self.assertIn('base_link vs gripper_l_l2', result.msg)
        self.assertIn('base_link vs gripper_r_r2', result.msg)
        self.assertEqual(self.link.positions['lift_joint'], 0.0)  # nothing was sent

    def test_the_clear_neighbour_is_accepted(self):
        self.guard_from({URL_KEY: self.shadow_url})
        self.assertEqual(self.lift(-0.20).status, 'succeeded')

    def test_guard_off_only_warns_and_the_move_goes_on(self):
        self.guard_from({URL_KEY: self.shadow_url, 'ROBOT_BODY_SHADOW_GUARD': '0'})
        with self.assertLogs('robot_body.shadow', 'WARNING'):
            self.assertEqual(self.lift(-0.25).status, 'succeeded')

    def test_a_silent_shadow_lets_the_command_through_with_a_warning(self):
        self.guard_from({URL_KEY: 'http://127.0.0.1:1'})
        with self.assertLogs('robot_body.shadow', 'WARNING'):
            self.assertEqual(self.lift(-0.25).status, 'succeeded')

    def test_without_a_guard_nothing_changes(self):
        self.assertIsNone(self.api.command_guard)
        self.assertEqual(self.lift(-0.25).status, 'succeeded')


@unittest.skipUnless(BODY, 'needs mujoco and robot_body')
class Wiring(unittest.TestCase):
    """real/__main__.build gives the api the guard only when ROBOT_BODY_SHADOW_URL is set."""

    def built(self, environ):
        latch = tempfile.mkdtemp(prefix='sg2_guard_latch_')
        with mock.patch.dict(os.environ, environ):
            if URL_KEY not in environ:
                os.environ.pop(URL_KEY, None)  # the patch restores it afterwards
            api, service = build(parse_args(['--port', '0', '--link', 'fake', '--profile', 'ffw_sg2', '--latch-dir', latch]))
        self.addCleanup(api.close)
        return api

    def test_unset_means_no_guard(self):
        self.assertIsNone(self.built({}).command_guard)

    def test_set_means_a_guard(self):
        self.assertTrue(callable(self.built({URL_KEY: 'http://127.0.0.1:1'}).command_guard))


if __name__ == '__main__':
    unittest.main()
