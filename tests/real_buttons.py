"""Runs the dashboard's buttons of the real robot (configs/buttons_real.json) on a service with a FakeLink.

A button is run the way the dashboard runs it: robot_agent's own plan reader (`UnifiedAgent._parse_plan`), its step
runner (`UnifiedAgent._exec_task_direct`, which parses the arguments) and `SkillRegistry.execute`; only the registry
is built here, from the skill table of real mode. The service is the real one (`python -m aiworker_robot.real`) on a
FakeLink with the SG2 profile and the SG2 kinematics: nothing here can reach a robot, and `offline_guard` (imported
first by the test modules) allows loopback ports of this process only.
"""
import importlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from aiworker_robot.configs import real_pack, skills_config
from aiworker_robot.real.__main__ import build, parse_args

ROOT = Path(__file__).resolve().parents[1]
CONFIGS = ROOT / 'aiworker_robot' / 'configs'
KINEMATICS = 'aiworker_robot.real.sg2_kinematics:build'  # what run_real.sh passes to --kinematics
ARM_PLAN = 'robot_arm::by="operator"'  # the Arm button
# an elbow-bent state (the one the straight-line tests use): the startup pose of the SG2 is a straight arm, a singularity
BENT = {'arm_l_joint2': 0.3, 'arm_l_joint4': -1.2, 'arm_l_joint6': 0.5,
        'arm_r_joint2': -0.3, 'arm_r_joint4': -1.2, 'arm_r_joint6': 0.5}
# skills that only read, only touch the safety layer, or drive the base: they move no joint
NO_MOTION_SKILLS = ('robot_arm', 'robot_disarm', 'robot_stop', 'robot_safety', 'arm_joints', 'arm_pose', 'move_base')


def real_buttons():
    """The list of buttons of the real set, as the dashboard gets it."""
    return json.loads((CONFIGS / 'buttons_real.json').read_text())


def skills_of(plan):
    """The skill names of the steps of a plan text, read by robot_agent's own plan reader."""
    from robot_agent.core.plan_skill import plan_lines  # noqa: PLC0415
    return [name for _, group in plan_lines(plan) for name, _ in group]


def moves_joints(button):
    """True when the button's plan may move a joint (everything but the reads and the safety buttons)."""
    return not set(skills_of(button['plan'])) <= set(NO_MOTION_SKILLS)


def real_registry():
    """A robot_agent SkillRegistry holding the skills of real mode (the table the adapter gives it)."""
    from robot_agent.core.skill_registry import SkillRegistry  # noqa: PLC0415
    with mock.patch.dict(os.environ, {real_pack.REAL_ENV: '1'}):
        table = dict(importlib.reload(skills_config).SKILL_CONFIGS)
    importlib.reload(skills_config)  # back to the table of the unchanged environment
    registry = SkillRegistry(tempfile.mkdtemp(prefix='button_skills_'))
    for name, (module, func) in table.items():
        registry.register_internal(name, module, func)
    return registry


def run_plan(registry, plan):
    """Run a plan text the way `UnifiedAgent.run_direct` does; returns (isdone, [step result, ...])."""
    from robot_agent.core.unified_agent import UnifiedAgent  # noqa: PLC0415
    agent = SimpleNamespace(skill_registry=registry)  # the two methods below only need the registry
    ctx, results = {'isdone': True}, []
    for group in UnifiedAgent._parse_plan(agent, plan):
        if not ctx.get('isdone', True):  # the dashboard stops at the first failed step
            break
        result = UnifiedAgent._exec_task_direct(agent, group[0], None, ctx)
        ctx.update(result)
        results.append(result)
    return bool(ctx.get('isdone', True)), results


class RealButtonsTest(unittest.TestCase):
    """The real service on a FakeLink (SG2 profile and kinematics) and the registry of real mode, in this process.

    `start_from` = joint values put on the link before the test (the SG2 starts all zero)."""

    start_from = {}
    profile_dir = None  # a folder holding another ffw_sg2.yaml for the service (None = the repo's profile/)

    def setUp(self):
        env = {real_pack.REAL_ENV: '1', 'AIWORKER_PROFILE': 'ffw_sg2'}  # what run_real.sh exports to the agent
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        argv = ['--port', '0', '--link', 'fake', '--profile', 'ffw_sg2', '--latch-dir', tempfile.mkdtemp(prefix='button_latch_'),
                '--kinematics', KINEMATICS]
        if self.profile_dir:
            argv += ['--profile-dir', str(self.profile_dir)]
        self.api, self.service = build(parse_args(argv))
        self.addCleanup(self.api.close)
        self.addCleanup(self.service.close)
        self.service.start()
        os.environ['AIWORKER_SCENE_URL'] = 'http://127.0.0.1:%d' % self.service.port  # restored by the patcher
        self.link, self.profile = self.api.link, self.api.profile
        self.link.positions.update(self.start_from)
        self.registry = real_registry()

    def reset(self, armed):
        """The link back at the starting state with nothing sent, the service disarmed or armed (between two buttons)."""
        self.api.disarm()
        self.link.positions.update({name: 0.0 for name in self.link.positions})
        self.link.positions.update(self.start_from)
        self.link.sent.clear()
        if armed:
            self.arm()

    def limit_of_step(self, joint):
        """The largest change of one joint a single command may make: 0.02 m for the lift, 0.1 rad for the others."""
        config = self.api.config
        return config.step_m if self.profile.joints[joint].kind == 'prismatic' else config.step_rad

    def assert_every_command_inside_the_clip(self, before, message=''):
        """Every command a button sent to the link moved each joint by at most one clipped step from where it stood.

        A button may send many commands now (the skills split a long move); the service's clip holds for each of them."""
        where = dict(before)
        for goal in self.link.sent:
            for point in goal.points:
                for joint, value in point.positions.items():
                    self.assertLessEqual(abs(value - where[joint]), self.limit_of_step(joint) + 1e-9, (joint, message))
            where.update(goal.points[-1].positions)

    def press(self, button):
        """Press a button: (isdone, [step result]) of its plan."""
        return run_plan(self.registry, button['plan'])

    def arm(self):
        """Press the Arm button."""
        done, results = run_plan(self.registry, ARM_PLAN)
        self.assertTrue(done, results)
