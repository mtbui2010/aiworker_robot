"""SIM_RATE for the SG2 sim: MujocoLink runs `rate` sim seconds per wall second (robot_body docs/sim_rate.md).

Short real runs (each under 3 s): sim time against the wall clock, the hooks robot_body's contract suite checks, the
/health fields (the sim link only), and the start of the service (a real link never gets a factor).
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import contextlib
import io
import os
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault('MUJOCO_GL', 'egl')  # headless rendering; set before mujoco is imported
sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helper next to the tests, also under -m unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'sim' / 'scripts'))  # scene_loader
from body_needed import needs_body  # noqa: E402

from aiworker_robot.real.link import FakeLink, TrajectoryPoint  # noqa: E402
from aiworker_robot.real.profile import load_real_profile  # noqa: E402

try:
    import mujoco  # noqa: F401
    import scene_loader
    READY = scene_loader.models_available()
except ImportError:  # the system python has no mujoco
    READY = False

PROFILE = load_real_profile('ffw_sg2')
ARM, MOVER = 'arm_l_controller', 'arm_l_joint1'
ENV = 'ROBOT_BODY_SIM_RATE'


def factor_over(link, seconds):
    """Sim seconds per wall second of the link's world over a short real run."""
    time.sleep(0.2)  # let the thread settle
    sim0, wall0 = link.world.now(), time.monotonic()
    time.sleep(seconds)
    return (link.world.now() - sim0) / (time.monotonic() - wall0)


def goal_wall_time(link, seconds):
    """Wall seconds a one-point goal of `seconds` sim seconds takes to end, and how it ended."""
    start = time.monotonic()
    goal = link.send_trajectory(ARM, [MOVER], [TrajectoryPoint({MOVER: 0.2}, seconds)])
    outcome = goal.wait(10)
    return time.monotonic() - start, outcome.status


@needs_body
@unittest.skipUnless(READY, 'needs the sim python (mujoco) and sim/scripts/fetch_models.sh to have run')
class MujocoLinkRate(unittest.TestCase):
    def opened(self, rate=None):
        from aiworker_robot.real.mujoco_link import MujocoLink
        link = MujocoLink(PROFILE) if rate is None else MujocoLink(PROFILE, rate=rate)
        link.open()
        self.addCleanup(link.close)
        return link

    def test_rate_2_advances_sim_time_twice_as_fast_as_the_wall(self):
        self.assertTrue(1.6 < factor_over(self.opened(2.0), 1.5) < 2.4)

    def test_rate_1_is_the_old_pace(self):
        self.assertTrue(0.85 < factor_over(self.opened(1.0), 1.5) < 1.15)

    def test_set_rate_changes_a_running_link(self):
        link = self.opened(1.0)
        link.set_rate(2.0)
        self.assertEqual(link.rate(), 2.0)
        self.assertTrue(1.6 < factor_over(link, 1.2) < 2.4)

    def test_the_hooks_meet_robot_bodys_contract(self):
        from robot_body.sim_rate import check_sim_rate_hooks
        self.assertEqual(check_sim_rate_hooks(self.opened(2.0)), [])

    def test_achieved_is_measured_while_it_runs(self):
        link = self.opened(2.0)
        time.sleep(1.2)
        self.assertTrue(1.6 < link.achieved() < 2.4)

    def test_health_shows_both_fields_for_the_sim_link_and_nothing_for_a_real_link(self):
        from robot_body.sim_rate import health_fields
        link = self.opened(2.0)
        time.sleep(1.0)
        fields = health_fields(link)
        self.assertEqual(fields['sim_rate'], 2.0)
        self.assertIn('sim_rate_achieved', fields)
        self.assertEqual(health_fields(FakeLink(PROFILE.joint_names())), {})

    def test_a_goal_finishes_in_about_half_the_wall_time_at_rate_2(self):
        slow, status_slow = goal_wall_time(self.opened(1.0), 1.5)
        fast, status_fast = goal_wall_time(self.opened(2.0), 1.5)
        self.assertEqual((status_slow, status_fast), ('succeeded', 'succeeded'))
        self.assertLess(fast, 0.7 * slow)
        self.assertLess(fast + slow, 6.0)

    def test_a_base_command_goes_as_far_as_it_was_planned_at_rate_2(self):
        # the base driver plans in wall seconds: a faster clock must not double the distance
        distances = {}
        for rate in (1.0, 2.0):
            link = self.opened(rate)
            if not link.has_base():
                self.skipTest('this profile has no base')
            start = link.true_base_pose()
            link.send_base_velocity(0.2, 0.0, 0.0, 1.0)
            time.sleep(1.3)
            end = link.true_base_pose()
            distances[rate] = abs(end.x - start.x)
        self.assertAlmostEqual(distances[2.0], distances[1.0], delta=0.05)


@needs_body
class ServiceStart(unittest.TestCase):
    def build(self, link, **env):
        from aiworker_robot.real import __main__ as start
        with mock.patch.dict(os.environ, env):
            if ENV not in env:
                os.environ.pop(ENV, None)  # unset means the default of the link kind
            return start.resolve_link_rate(link)

    def test_a_sim_link_defaults_to_2_and_takes_the_word(self):
        self.assertEqual(self.build('mujoco'), 2.0)
        self.assertEqual(self.build('mujoco', **{ENV: '3'}), 3.0)

    def test_a_real_link_runs_at_1_and_refuses_another_rate(self):
        from robot_body.sim_rate import SimRateError
        self.assertEqual(self.build('ros2'), 1.0)
        self.assertEqual(self.build('ros2', **{ENV: '1'}), 1.0)
        with self.assertRaises(SimRateError):
            self.build('ros2', **{ENV: '2'})

    def test_main_prints_one_line_and_stops_a_real_link_asked_for_rate_2(self):
        from aiworker_robot.real import __main__ as start
        with mock.patch.dict(os.environ, {ENV: '2'}), contextlib.redirect_stdout(io.StringIO()) as out:
            code = start.main(['--link', 'ros2', '--port', '0'])
        self.assertEqual(code, 1)
        self.assertEqual(len(out.getvalue().strip().splitlines()), 1)
        self.assertIn('rate 1', out.getvalue())


@needs_body
class Declared(unittest.TestCase):
    def test_every_variant_declares_sim_rate_as_an_override_with_a_reason_and_a_test(self):
        from robot_body.unified.declaration import load_declaration
        root = Path(__file__).resolve().parents[1]
        for variant in ('ffw_sg2', 'ffw_bg2', 'ffw_sg2_pi05', 'ffw_sh5'):
            said = load_declaration(root / 'robot.yaml', variant, None).effective_behaviours['sim_rate']
            self.assertEqual(said['mode'], 'override', variant)
            self.assertTrue(said['reason'].strip(), variant)
            self.assertTrue((root / said['ref']).is_file(), variant)


if __name__ == '__main__':
    unittest.main()
