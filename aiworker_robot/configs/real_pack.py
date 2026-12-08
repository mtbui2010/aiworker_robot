"""The part of the skill pack that exists only with the REAL robot service (aiworker_robot/real, docs/real_robot.md).

The safety skills robot_disarm, robot_stop and robot_safety talk to routes that only the real service has. They are
listed (skills_config.py) and declared (manifest_real.yaml, merged into manifest.yaml by the adapter) only when
`AIWORKER_REAL_ROBOT=1`; without it the sim's pack is exactly what it was.
`robot_arm` is NOT one of them: it is an operator action (the dashboard's Arm button), so it is never in the manifest
that the planners read. It is only in the registry table, under OPERATOR_SKILL_CONFIGS, so that the button can run it.
"""
import os
from pathlib import Path

import yaml

REAL_ENV = 'AIWORKER_REAL_ROBOT'  # the one switch of the real robot: skills, manifest and dashboard buttons
REAL_SKILL_CONFIGS = {
    'robot_disarm': ('aiworker_robot.skills.robot_safety', 'robot_disarm'),
    'robot_stop': ('aiworker_robot.skills.robot_safety', 'robot_stop'),
    'robot_safety': ('aiworker_robot.skills.robot_safety', 'robot_safety'),
    'move_base': ('aiworker_robot.skills.base', 'move_base'),  # POST /base/move: the swerve base, small relative moves
}
OPERATOR_SKILL_CONFIGS = {'robot_arm': ('aiworker_robot.skills.robot_safety', 'robot_arm')}  # for the Arm button, not a planner step
CONFIGS = Path(__file__).resolve().parent


def real_mode(env=None):
    """True when AIWORKER_REAL_ROBOT is 1, true or yes in `env` (default: the process environment)."""
    return str((os.environ if env is None else env).get(REAL_ENV, '')).strip().lower() in ('1', 'true', 'yes')


def manifest_data(env=None):
    """The manifest as a dict: manifest.yaml, plus manifest_real.yaml's skills and pack actions in real mode."""
    data = yaml.safe_load((CONFIGS / 'manifest.yaml').read_text(encoding='utf-8'))
    if real_mode(env):
        extra = yaml.safe_load((CONFIGS / 'manifest_real.yaml').read_text(encoding='utf-8'))
        data['skills'] = list(data['skills']) + list(extra['skills'])
        data['pack']['actions'] = dict(data['pack']['actions'], **extra['pack']['actions'])
    return data
