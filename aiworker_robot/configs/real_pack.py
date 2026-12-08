"""The part of the skill pack that exists only with the REAL robot service (aiworker_robot/real, docs/real_robot.md).

The four safety skills (robot_arm, robot_disarm, robot_stop, robot_safety) talk to routes that only the real
service has. They are listed (skills_config.py) and declared (manifest_real.yaml, merged into manifest.yaml by the
adapter) only when `AIWORKER_REAL_ROBOT=1`; without it the sim's pack is exactly what it was.
"""
import os
from pathlib import Path

import yaml

REAL_ENV = 'AIWORKER_REAL_ROBOT'  # the one switch of the real robot: skills, manifest and dashboard buttons
REAL_SKILL_CONFIGS = {
    'robot_arm': ('aiworker_robot.skills.robot_safety', 'robot_arm'),
    'robot_disarm': ('aiworker_robot.skills.robot_safety', 'robot_disarm'),
    'robot_stop': ('aiworker_robot.skills.robot_safety', 'robot_stop'),
    'robot_safety': ('aiworker_robot.skills.robot_safety', 'robot_safety'),
}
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
