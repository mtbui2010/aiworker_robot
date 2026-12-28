"""The skills of the REAL robot service (aiworker_robot/real, docs/real_robot.md), which are the COMMON part of the pack.

The safety skills robot_disarm, robot_stop and robot_safety talk to routes that only the real service (and its twin in the
SG2 sim) has. They are listed (skills_config.py) and declared (manifest_real.yaml, merged into manifest.yaml by the adapter)
for EVERY site; where a route is missing, the skill answers with its own error. `AIWORKER_REAL_ROBOT=1` still marks the
real robot (its site, connections, the Arm button's meaning), no longer which skills exist.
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
# the served pi0.5 policy on both arms (docs/vla_bin.md): typed as `vla_bin::bin the bottle`; real robot only, because it reads the
# cameras through rclpy (the agent of the real robot runs in the container that has it), and in no manifest: not a planner step
VLA_SKILL_CONFIGS = {'vla_bin': ('aiworker_robot.skills.vla_bin', 'vla_bin')}
# the same run with an absolute and a relative policy switched by phase (docs/vla_bin.md)
VLA_MIX_SKILL_CONFIGS = {'vla_bin_mix': ('aiworker_robot.skills.vla_bin_mix', 'vla_bin_mix')}
# accept or drop the episode a to_train run recorded (the dashboard's "VLA episode" buttons); moves nothing
VLA_REVIEW_SKILL_CONFIGS = {'vla_review': ('aiworker_robot.skills.vla_review', 'vla_review')}
CONFIGS = Path(__file__).resolve().parent


def real_mode(env=None):
    """True when AIWORKER_REAL_ROBOT is 1, true or yes in `env` (default: the process environment)."""
    return str((os.environ if env is None else env).get(REAL_ENV, '')).strip().lower() in ('1', 'true', 'yes')


def manifest_data(env=None):
    """The manifest as a dict: manifest.yaml plus manifest_real.yaml's skills and pack actions, the same for every site
    (`env` is kept so that callers need no change)."""
    data = yaml.safe_load((CONFIGS / 'manifest.yaml').read_text(encoding='utf-8'))
    extra = yaml.safe_load((CONFIGS / 'manifest_real.yaml').read_text(encoding='utf-8'))
    data['skills'] = list(data['skills']) + list(extra['skills'])
    data['pack']['actions'] = dict(data['pack']['actions'], **extra['pack']['actions'])
    return data
