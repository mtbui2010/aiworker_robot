"""Runs the dashboard's buttons of the SG2 on the SG2 in MuJoCo: the real service on MujocoLink, real physics.

A button is run the way the dashboard runs it (see tests/real_buttons.py: robot_agent's plan reader, step runner and
SkillRegistry); only the service differs: `--link mujoco` instead of a FakeLink. The skill table is the one of the SG2 sim
(ROBOT=ffw_sg2: the motion skills and the service's safety skills, no AIWORKER_REAL_ROBOT). Needs the sim python (mujoco) and
the robot model (sim/scripts/fetch_models.sh). Nothing here can reach a robot, and `offline_guard` allows loopback only.

As a script it runs every button from four starting states and writes the table (docs/sg2_buttons.md):
    python tests/sg2_sim_buttons.py --table docs/sg2_buttons.md [--json out.json] [--only id,id]
"""
import offline_guard  # noqa: F401, I001  (first: nothing may reach a running sim)
import argparse
import importlib
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from unittest import mock

os.environ.setdefault('MUJOCO_GL', 'egl')  # headless rendering; set before mujoco is imported
sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helpers next to the tests
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'sim' / 'scripts'))  # scene_loader

from real_buttons import ARM_PLAN, real_buttons, run_plan  # noqa: E402

try:
    import mujoco
    import scene_loader
    READY = scene_loader.models_available()
except ImportError:  # the system python has no mujoco
    READY = False

ROBOT = 'ffw_sg2'  # the variant of robot.yaml that runs as the SG2 sim
STARTS = ('ready', 'pick_ready', 'work_ready')  # the poses an armed button is pressed from


def sim_registry():
    """A robot_agent SkillRegistry holding the skills of the SG2 sim (ROBOT=ffw_sg2, not the real robot's switch)."""
    from robot_agent.core.skill_registry import SkillRegistry  # noqa: PLC0415
    from aiworker_robot.configs import skills_config  # noqa: PLC0415
    with mock.patch.dict(os.environ, {'ROBOT': ROBOT}):
        table = dict(importlib.reload(skills_config).SKILL_CONFIGS)
    importlib.reload(skills_config)  # back to the table of the unchanged environment
    registry = SkillRegistry(tempfile.mkdtemp(prefix='sim_button_skills_'))
    for name, (module, func) in table.items():
        registry.register_internal(name, module, func)
    return registry


class SimService:
    """The one service on one MujocoLink (compiling the scene takes seconds), with the registry of the SG2 sim."""

    def __init__(self):
        self.patch = mock.patch.dict(os.environ, {'ROBOT': ROBOT, 'AIWORKER_PROFILE': ROBOT})
        os.environ.pop('AIWORKER_REAL_ROBOT', None)  # the SG2 sim is not the real robot
        self.patch.start()
        from aiworker_robot.real.__main__ import build, parse_args  # noqa: PLC0415
        latch = tempfile.mkdtemp(prefix='sim_button_latch_')
        self.api, self.service = build(parse_args(['--port', '0', '--link', 'mujoco', '--latch-dir', latch]))
        self.service.start()
        os.environ['AIWORKER_SCENE_URL'] = 'http://127.0.0.1:%d' % self.service.port  # the skills' client finds the service
        self.link, self.world, self.profile = self.api.link, self.api.link.world, self.api.profile
        self.registry = sim_registry()
        self.snapshot = mujoco.MjData(self.world.model)  # the world as it starts: every button starts from it
        with self.world.lock:
            mujoco.mj_copyData(self.snapshot, self.world.model, self.world.data)

    def close(self):
        self.service.close()
        self.api.close()
        self.patch.stop()

    # ----- states -----
    def put(self, pose):
        """Put the robot in a named pose at once (a teleport of the test, not a motion): arm joints of `pose`, servos told to hold."""
        with self.world.lock:
            mujoco.mj_copyData(self.world.data, self.world.model, self.snapshot)  # the starting world, items back on the bench
            for joint, value in self.profile.poses.get(pose, {}).items():
                address, _, dof = self.link._indices[joint]
                self.world.data.qpos[address], self.world.data.qvel[dof] = value, 0.0
            mujoco.mj_forward(self.world.model, self.world.data)
            self.link._hold.update(self.link._measured())

    def reset(self, pose='ready', armed=False):
        """A fresh state: goals cancelled, the world at `pose`, the service disarmed or armed (between two buttons)."""
        self.api.disarm()
        self.link.cancel_all()
        self.put(pose)
        time.sleep(1.0)  # the servos settle on the teleported pose before anything is judged
        if armed:
            done, results = run_plan(self.registry, ARM_PLAN)
            assert done, results

    def joints(self):
        """{joint: position} now."""
        return dict(self.link.sample().positions)

    def tool_poses(self):
        """{arm: [x, y, z]} of both tools now, m (the service's own model)."""
        return {arm: [round(v, 3) for v in self.api.tool_pose(arm)['position']] for arm in ('left', 'right')}

    def press(self, button):
        """Press a button: (isdone, [step result])."""
        return run_plan(self.registry, button['plan'])


def summary_of_motion(before, after):
    """A short text of what moved: the biggest joint changes in degrees (m for the lift), at most three."""
    changes = {joint: after[joint] - before[joint] for joint in after if abs(after[joint] - before[joint]) > 0.005}
    if not changes:
        return 'nothing moved'
    top = sorted(changes, key=lambda joint: -abs(changes[joint]))[:3]
    parts = ['%s %+.0f mm' % (joint, changes[joint] * 1000) if joint == 'lift_joint'
             else '%s %+.1f deg' % (joint.replace('arm_', '').replace('_joint', 'j'), changes[joint] * 57.2958) for joint in top]
    return '%d joints: %s' % (len(changes), ', '.join(parts))


def press_from(service, button, pose, armed):
    """One press from a state; the dict of what the button said and where the robot ended."""
    service.reset(pose, armed)
    before, started = service.joints(), time.monotonic()
    done, results = service.press(button)
    after = service.joints()
    return {'done': done, 'seconds': round(time.monotonic() - started, 1),
            'msg': ' | '.join(str(result.get('msg')) for result in results),
            'status': [result.get('status') for result in results], 'codes': [result.get('code') for result in results],
            'motion': summary_of_motion(before, after), 'tools': service.tool_poses(), 'steps': [result.get('steps') for result in results]}


def run_all(service, only=None, log=print):
    """{button id: {'button': button, 'disarmed': press, 'ready': press, 'pick_ready': press, 'work_ready': press}}."""
    table = {}
    for button in real_buttons():
        if only and button['id'] not in only:
            continue
        row = {'button': button, 'disarmed': press_from(service, button, 'ready', armed=False)}
        for pose in STARTS:
            row[pose] = press_from(service, button, pose, armed=True)
        table[button['id']] = row
        log('%-14s disarmed=%s ready=%s pick_ready=%s work_ready=%s' % (
            button['id'], row['disarmed']['done'], row['ready']['done'], row['pick_ready']['done'], row['work_ready']['done']))
    return table


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--json', help='write the raw results here')
    parser.add_argument('--only', default='', help='comma separated button ids')
    args = parser.parse_args(argv)
    if not READY:
        print('needs the sim python (mujoco) and sim/scripts/fetch_models.sh')
        return 1
    service = SimService()
    try:
        table = run_all(service, {part for part in args.only.split(',') if part})
    finally:
        service.close()
    if args.json:
        Path(args.json).write_text(json.dumps(table, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
