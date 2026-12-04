"""A skill run from a robot_agent plan also gets the earlier steps' results as parameters."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import unittest

from fake_motion_server import FakeMotionTest
from test_skill_contract import CALLS

from aiworker_robot.skills.arm import movel
from aiworker_robot.skills.head import moveh
from aiworker_robot.skills.lift import dlift

# what robot_agent merges into the next step: always `isdone`, then every key of the earlier results
CONTEXT = {'isdone': True, 'msg': 'lift done', 'status': 'succeeded', 'position': -0.1, 'blocked': False,
           'opening_mm': 50.0, 'final_deg': {}, 'ins': {}, 'object': 'cube', 'target': [0, 0, 0]}


class PlanContext(FakeMotionTest):
    def test_every_motion_skill_accepts_the_context_of_a_plan(self):
        for func, params in CALLS:
            out = func(node=None, **dict(CONTEXT, **params))
            self.assertTrue(out['isdone'], (func.__name__, out))

    def test_the_first_step_of_a_plan_runs(self):  # the reported failure: dlift::0.1
        out = dlift(None, inputs='-0.1', isdone=True)
        self.assertTrue(out['isdone'], out)

    def test_context_alone_does_not_count_as_a_move(self):
        out = movel(None, **CONTEXT)
        self.assertFalse(out['isdone'], out)
        self.assertEqual(self.robot.posts('/move_cartesian'), [])

    def test_a_head_move_does_not_turn_the_wrist_of_the_next_step(self):
        ctx = {'isdone': True}
        ctx.update(moveh(None, ry=20, rz=10))
        before = self.robot.poses['left']['quaternion']
        self.assertTrue(movel(None, **dict(ctx, dz=0.05))['isdone'])
        sent = self.robot.posts('/move_cartesian')[-1]['quaternion']
        for now, was in zip(sent, before):
            self.assertAlmostEqual(now, was)

    def test_a_direct_call_still_refuses_an_unknown_name(self):
        self.assertFalse(dlift(None, inputs=-0.1, force=3)['isdone'])


if __name__ == '__main__':
    unittest.main()
