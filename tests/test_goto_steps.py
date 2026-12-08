"""A go-to move of a skill is split into several clipped steps (aiworker_robot/skills/_stepper.py).

The service clips every request (0.1 rad / 0.02 m) and says so; the stepper repeats the request, each time through
the service, until the target is reached, a step is refused or stopped, or the time budget ends. These tests use a
small stand-in for the client that clips like the service, so nothing here needs a robot or a service.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import math
import unittest

from aiworker_robot.skills import _stepper

STEP = 0.1  # rad: the service's clip


def reply(success, status, message='', code='', final=None, clipped=False, blocked=False):
    """A move reply in the shape of MotionClient._reply."""
    return {'success': success, 'status': status, 'message': message, 'code': code, 'final': dict(final or {}),
            'blocked': blocked, 'clipped': clipped}


class ClippingClient:
    """Moves like the service: one step of at most STEP per joint per call, the direction kept.

    `script` = {call number: reply} replaces the answer of that call (a refusal, a stop); `stuck` = the joints do not move."""

    def __init__(self, start, script=None, stuck=False):
        self.joints = dict(start)
        self.calls, self.script, self.stuck = [], dict(script or {}), stuck

    def joint_state(self):
        return dict(self.joints)

    def move_joints(self, targets, speed_scale=1.0):
        self.calls.append(dict(targets))
        if len(self.calls) in self.script:
            return self.script[len(self.calls)]
        begin = {name: self.joints[name] for name in targets}  # where this step starts (the real service says it)
        deltas = {name: value - self.joints[name] for name, value in targets.items()}
        worst = max(abs(delta) for delta in deltas.values())
        factor = 1.0 if worst <= STEP else STEP / worst
        if not self.stuck:
            for name, delta in deltas.items():
                self.joints[name] += delta * factor
        final = {name: self.joints[name] for name in targets}
        if factor < 1.0:
            out = reply(False, 'aborted', 'step limited: the limit is per command', 'software', final, clipped=True)
            return dict(out, start=begin)
        return reply(True, 'succeeded', 'at the target', '', final)


class JointSteps(unittest.TestCase):
    def test_a_long_move_is_made_in_clipped_steps_until_the_target(self):
        client = ClippingClient({'a': 0.0, 'b': 1.0})
        out = _stepper.go_joints(client, {'a': 0.5, 'b': 0.8})
        self.assertTrue(out['success'], out)
        self.assertEqual(len(client.calls), 5)  # 0.5 rad at 0.1 rad a step
        self.assertAlmostEqual(client.joints['a'], 0.5)
        self.assertAlmostEqual(client.joints['b'], 0.8)  # the shorter joint arrived with the longer one
        self.assertEqual((out['steps'], out['fraction']), (5, 1.0))

    def test_a_move_inside_one_step_is_one_request(self):
        client = ClippingClient({'a': 0.0})
        out = _stepper.go_joints(client, {'a': 0.05})
        self.assertTrue(out['success'])
        self.assertEqual(len(client.calls), 1)

    def test_every_step_goes_to_the_service_with_the_whole_target(self):
        client = ClippingClient({'a': 0.0})
        _stepper.go_joints(client, {'a': 0.3})
        self.assertTrue(all(call == {'a': 0.3} for call in client.calls), client.calls)  # the clip stays the service's

    def test_a_refusal_in_the_middle_ends_the_move_and_gives_the_services_reason(self):
        refused = reply(False, 'rejected', 'disarmed (disarmed on request): arm the robot first', 'software')
        client = ClippingClient({'a': 0.0}, script={3: refused})
        out = _stepper.go_joints(client, {'a': 0.9})
        self.assertFalse(out['success'])
        self.assertEqual((out['status'], out['message']), ('rejected', refused['message']))
        self.assertEqual(len(client.calls), 3)  # nothing was sent after the refusal
        self.assertFalse(out.get('partial'))

    def test_a_stop_in_the_middle_ends_the_move(self):
        stopped = reply(False, 'canceled', 'cancelled', 'cancelled', {'a': 0.25})
        client = ClippingClient({'a': 0.0}, script={3: stopped})
        out = _stepper.go_joints(client, {'a': 0.9})
        self.assertEqual(out['status'], 'canceled')
        self.assertEqual(len(client.calls), 3)

    def test_an_emergency_stop_ends_the_move(self):
        estop = reply(False, 'estopped', 'the emergency stop is latched', 'estop')
        client = ClippingClient({'a': 0.0}, script={2: estop})
        self.assertEqual(_stepper.go_joints(client, {'a': 0.9})['status'], 'estopped')
        self.assertEqual(len(client.calls), 2)

    def test_the_time_budget_ends_a_long_move_as_in_progress_with_the_reached_share(self):
        client = ClippingClient({'a': 0.0})
        out = _stepper.go_joints(client, {'a': 1.0}, budget_s=0.0)  # one step, then the budget is over
        self.assertFalse(out['success'])
        self.assertEqual((out['status'], out['partial'], out['steps']), ('in_progress', True, 1))
        self.assertAlmostEqual(out['fraction'], 0.1)
        self.assertIn('10%', out['message'])
        self.assertEqual(len(client.calls), 1)

    def test_a_move_that_makes_no_progress_is_a_blocked_failure_not_an_endless_loop(self):
        client = ClippingClient({'a': 0.0}, stuck=True)
        out = _stepper.go_joints(client, {'a': 0.9})
        self.assertFalse(out['success'])
        self.assertEqual((out['status'], out['code']), ('aborted', 'blocked'))
        self.assertIn('no progress', out['message'])
        self.assertLessEqual(len(client.calls), 3)

    def test_a_target_that_the_robot_is_already_at_is_one_request(self):
        client = ClippingClient({'a': 0.3})
        self.assertTrue(_stepper.go_joints(client, {'a': 0.3})['success'])
        self.assertEqual(len(client.calls), 1)

    def test_a_failed_step_that_is_not_a_clip_is_returned_as_it_is(self):
        blocked = reply(False, 'aborted', 'target not reached: a is at 0.1, wanted 0.2', 'blocked', {'a': 0.1})
        client = ClippingClient({'a': 0.0}, script={2: blocked})
        out = _stepper.go_joints(client, {'a': 0.9})
        self.assertEqual((out['status'], out['code']), ('aborted', 'blocked'))
        self.assertEqual(len(client.calls), 2)


class StopBetweenSteps(unittest.TestCase):
    """A Stop (POST /stop) that lands between two requests cancels nothing that runs: the service counts it, the stepper sees it."""

    class Counting(ClippingClient):
        """A client whose service counts the stops and reports them in /safety; `stop_after` = the call after which one lands."""

        def __init__(self, stop_after, **kwargs):
            super().__init__({'a': 0.0}, **kwargs)
            self.stops, self.stop_after = 0, stop_after

        def fetch(self, path, body=None, keys=()):
            return {'armed': True, 'stops': self.stops}

        def move_joints(self, targets, speed_scale=1.0):
            out = super().move_joints(targets, speed_scale)
            if out.get('clipped'):
                out['stops'] = self.stops  # the count the service had when it answered
            if len(self.calls) == self.stop_after:
                self.stops += 1  # the Stop button, pressed as this step ended
            return out

    def test_a_stop_between_two_steps_ends_the_move_before_the_next_step(self):
        client = self.Counting(stop_after=2)
        out = _stepper.go_joints(client, {'a': 0.9})
        self.assertEqual((out['success'], out['status']), (False, 'canceled'))
        self.assertIn('Stop', out['message'])
        self.assertEqual(len(client.calls), 2)  # nothing was sent after the stop

    def test_without_a_stop_the_extra_read_changes_nothing(self):
        client = self.Counting(stop_after=99)
        self.assertTrue(_stepper.go_joints(client, {'a': 0.3})['success'])
        self.assertEqual(len(client.calls), 3)

    def test_a_service_with_no_safety_route_is_moved_as_before(self):
        from robot_body.skill.client import ServiceError  # noqa: PLC0415

        class NoRoute(ClippingClient):
            def fetch(self, path, body=None, keys=()):
                raise ServiceError('/safety refused (404)', 404, may_have_left=False)

        client = NoRoute({'a': 0.0})
        self.assertTrue(_stepper.go_joints(client, {'a': 0.3})['success'])


class GripperSteps(unittest.TestCase):
    """A gripper closes in clipped steps; stopping on something that holds is a success with `blocked`."""

    class Client:
        """Widths in m; one step of 10 mm; an optional object stops the close at `object_at`."""

        def __init__(self, width, object_at=None, script=None):
            self.width, self.object_at, self.script, self.calls = width, object_at, dict(script or {}), 0

        def state(self):
            return {'gripper': {'left': {'width': self.width}}}

        def move_gripper(self, name, width_m, speed_scale=1.0):
            self.calls += 1
            if self.calls in self.script:
                return self.script[self.calls]
            before, step = self.width, 0.01
            target = before + max(-step, min(step, width_m - before))
            if self.object_at is not None and target < self.object_at <= before + 1e-12:
                target = self.object_at
                self.width = target
                moved = before - target
                if moved >= 0.001:
                    return reply(True, 'succeeded', 'holding something', '', {name: target}, blocked=True)
                return reply(False, 'aborted', 'target not reached', 'blocked', {name: target})
            self.width = target
            if abs(width_m - target) > 1e-9:
                return reply(False, 'aborted', 'step limited', 'software', {name: target}, clipped=True)
            return reply(True, 'succeeded', 'at the target', '', {name: target})

    def test_a_close_is_made_in_steps(self):
        client = self.Client(0.1)
        out = _stepper.go_gripper(client, 'left', 0.0)
        self.assertTrue(out['success'], out)
        self.assertEqual(client.calls, 10)
        self.assertAlmostEqual(out['final']['left'], 0.0)

    def test_a_close_that_stops_on_an_object_is_done_with_blocked(self):
        client = self.Client(0.1, object_at=0.045)
        out = _stepper.go_gripper(client, 'left', 0.0)
        self.assertTrue(out['success'], out)
        self.assertTrue(out['blocked'])

    def test_an_object_met_at_the_very_start_of_a_step_still_counts_as_holding_when_the_close_moved_before(self):
        client = self.Client(0.1, object_at=0.05)  # a step ends exactly on the object: the next one moves nothing
        out = _stepper.go_gripper(client, 'left', 0.0)
        self.assertTrue(out['success'], out)
        self.assertTrue(out['blocked'])

    def test_a_close_blocked_with_no_motion_at_all_stays_a_failure(self):
        client = self.Client(0.05, object_at=0.05)
        out = _stepper.go_gripper(client, 'left', 0.0)
        self.assertFalse(out['success'], out)

    def test_a_refusal_is_the_services_own_words(self):
        refused = reply(False, 'rejected', 'the gripper angles are assumed', 'software')
        out = _stepper.go_gripper(self.Client(0.1, script={1: refused}), 'left', 0.0)
        self.assertEqual((out['status'], out['message']), ('rejected', 'the gripper angles are assumed'))


class CartesianFraction(unittest.TestCase):
    def test_the_share_is_the_distance_covered_on_the_line(self):
        self.assertAlmostEqual(_stepper.line_fraction([0, 0, 0], [0, 0, 0, 1], [0, 0, 0.5], [0, 0, 0, 1],
                                                      [0, 0, 0.2], [0, 0, 0, 1]), 0.4)

    def test_a_turn_counts_when_the_position_does_not_change(self):
        half_turn = [math.sin(math.pi / 4), 0, 0, math.cos(math.pi / 4)]  # 90 degrees about x
        eighth = [math.sin(math.pi / 8), 0, 0, math.cos(math.pi / 8)]  # 45 degrees about x
        share = _stepper.line_fraction([0, 0, 0], [0, 0, 0, 1], [0, 0, 0], half_turn, [0, 0, 0], eighth)
        self.assertAlmostEqual(share, 0.5)


if __name__ == '__main__':
    unittest.main()
