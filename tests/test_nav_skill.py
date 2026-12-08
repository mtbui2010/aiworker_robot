"""Job NV1: the `navigate_to` skill, which the Map tab's goal action runs. Pure: the child process and the service are replaced."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import importlib
import json
import os
import subprocess
import unittest
from unittest import mock

from aiworker_robot.configs import nav_pack, real_pack, skills_config
from aiworker_robot.skills import navigate


def report(**fields):
    base = {'goal': {'x': 1.0, 'y': 2.0, 'yaw': 0.0}, 'status': 'succeeded', 'error_code': 0,
            'final': {'x': 1.02, 'y': 1.98, 'yaw': 0.01}, 'error_m': 0.03, 'error_rad': 0.01, 'reached': True}
    return json.dumps(dict(base, **fields))


def child_says(output, cancelled=False):
    """Replace the child process: `_run` returns (code, output, cancelled)."""
    return mock.patch.object(navigate, '_run', return_value=(0, output, cancelled))


class Result(unittest.TestCase):
    def test_a_goal_reached_is_done_with_the_error_in_the_message(self):
        with child_says('feedback: 0.4 m to go\n' + report() + '\n'):
            result = navigate.navigate_to(x=1.0, y=2.0, rz=0.0)
        self.assertTrue(result['isdone'])
        self.assertIn('0.030 m', result['msg'])
        self.assertEqual(result['asked'], {'x': 1.0, 'y': 2.0, 'rz': 0.0})

    def test_nav2_giving_up_is_a_failure_with_its_error_code_and_where_the_base_is(self):
        with child_says(report(status='aborted', error_code=105, reached=False, error_m=1.6)):
            result = navigate.navigate_to(x=1.0, y=2.0)
        self.assertFalse(result['isdone'])
        self.assertIn('aborted', result['msg'])
        self.assertIn('105', result['msg'])
        self.assertIn('(1.02, 1.98)', result['msg'])

    def test_a_goal_that_nav2_calls_done_but_ended_off_target_is_not_a_success(self):
        with child_says(report(reached=False, error_m=0.4)):
            result = navigate.navigate_to(x=1.0, y=2.0)
        self.assertFalse(result['isdone'])
        self.assertIn('0.40 m', result['msg'])

    def test_a_timeout_has_the_timeout_code(self):
        with child_says(report(status='timeout', reached=False)):
            result = navigate.navigate_to(x=1.0, y=2.0)
        self.assertFalse(result['isdone'])
        self.assertEqual(result['code'], 'timeout')

    def test_no_result_line_says_to_look_for_nav2(self):
        with child_says('Traceback ...\nModuleNotFoundError: No module named nav2_msgs'):
            result = navigate.navigate_to(x=1.0, y=2.0)
        self.assertFalse(result['isdone'])
        self.assertIn('run_nav.sh start', result['msg'])
        self.assertIn('nav2_msgs', result['msg'])

    def test_the_agents_stop_is_a_cancelled_result(self):
        with child_says(report(status='canceled', reached=False), cancelled=True):
            result = navigate.navigate_to(x=1.0, y=2.0)
        self.assertFalse(result['isdone'])
        self.assertEqual(result['code'], 'cancelled')


class Arguments(unittest.TestCase):
    def test_a_goal_without_x_or_y_is_refused_and_nothing_is_started(self):
        with mock.patch.object(navigate, '_run') as run:
            self.assertFalse(navigate.navigate_to(y=1.0)['isdone'])
            self.assertFalse(navigate.navigate_to(x=1.0)['isdone'])
            self.assertFalse(navigate.navigate_to(x=float('nan'), y=1.0)['isdone'])
            self.assertFalse(navigate.navigate_to(x=1.0, y=1.0, timeout_s=0)['isdone'])
            self.assertFalse(navigate.navigate_to(x=1.0, y=1.0, timeout_s=10 ** 6)['isdone'])
        run.assert_not_called()

    def test_the_child_gets_the_yaw_in_degrees_the_way_the_map_tab_gives_it(self):
        command = navigate._command(1.5, -2.0, 90.0, 120.0)
        self.assertEqual(command[2:5], ['aiworker_robot.nav.goal', '1.5', '-2.0'])
        self.assertIn('90.0', command)
        self.assertIn('--degrees', command)


class FakeChild:
    """A child that ends after `after` polls; records signals."""

    def __init__(self, after, leaves_on_interrupt=True):
        self.polls, self.after, self.signals, self.killed, self.returncode = 0, after, [], False, 0
        self.leaves_on_interrupt = leaves_on_interrupt

    def communicate(self, timeout=None):
        self.polls += 1
        if self.killed or (self.signals and self.leaves_on_interrupt) or (not self.signals and self.polls > self.after):
            return report(status='canceled', reached=False) if self.signals else report(), None
        raise subprocess.TimeoutExpired('child', timeout)

    def send_signal(self, number):
        self.signals.append(number)

    def kill(self):
        self.killed = True


class Running(unittest.TestCase):
    def test_a_goal_that_finishes_by_itself_is_not_signalled_nor_does_it_stop_the_service(self):
        child = FakeChild(after=3)
        with mock.patch.object(navigate, '_stop_service') as stop_service:
            code, output, cancelled = navigate._run(['x'], stopped=lambda: False, popen=lambda *a, **k: child)
        self.assertFalse(cancelled)
        self.assertEqual(child.signals, [])
        stop_service.assert_not_called()
        self.assertIn('succeeded', output)

    def test_the_agents_stop_sends_the_services_stop_and_interrupts_the_child_once(self):
        child = FakeChild(after=100)
        with mock.patch.object(navigate, '_stop_service') as stop_service:
            _, _, cancelled = navigate._run(['x'], stopped=lambda: True, popen=lambda *a, **k: child)
        self.assertTrue(cancelled)
        stop_service.assert_called_once()
        self.assertEqual(len(child.signals), 1)

    def test_a_child_that_ignores_the_interrupt_is_killed_after_the_grace_time(self):
        child = FakeChild(after=100, leaves_on_interrupt=False)
        with mock.patch.object(navigate, '_stop_service'), mock.patch.object(navigate, 'GRACE_S', 0.5), mock.patch.object(navigate, 'POLL_S', 0.1):
            navigate._run(['x'], stopped=lambda: True, popen=lambda *a, **k: child)
        self.assertTrue(child.killed)


class Registration(unittest.TestCase):
    def tearDown(self):
        importlib.reload(skills_config)

    def table(self, env):
        with mock.patch.dict(os.environ, env, clear=False):
            for name in ('ROBOT', real_pack.REAL_ENV):
                if name not in env:
                    os.environ.pop(name, None)
            return dict(importlib.reload(skills_config).SKILL_CONFIGS)

    def test_the_sg2_sim_has_it_for_the_map_tab(self):
        self.assertEqual(self.table({'ROBOT': 'ffw_sg2'})['navigate_to'], ('aiworker_robot.skills.navigate', 'navigate_to'))

    def test_the_real_robot_and_the_bg2_sim_do_not(self):
        self.assertNotIn('navigate_to', self.table({real_pack.REAL_ENV: '1'}))  # Nav2 is not started on the robot
        self.assertNotIn('navigate_to', self.table({real_pack.REAL_ENV: '1', 'ROBOT': 'ffw_sg2'}))
        self.assertNotIn('navigate_to', self.table({}))
        self.assertNotIn('navigate_to', self.table({'ROBOT': 'ffw_bg2'}))

    def test_it_is_in_no_manifest_so_no_planner_is_told_about_it(self):
        for env in ({}, {real_pack.REAL_ENV: '1'}, {'ROBOT': 'ffw_sg2'}):
            self.assertNotIn('navigate_to', {skill['name'] for skill in real_pack.manifest_data(env)['skills']})

    def test_the_table_names_the_skill_module_of_this_repo(self):
        self.assertEqual(set(nav_pack.NAV_SKILL_CONFIGS), {'navigate_to'})
        self.assertTrue(callable(navigate.navigate_to))


if __name__ == '__main__':
    unittest.main()
