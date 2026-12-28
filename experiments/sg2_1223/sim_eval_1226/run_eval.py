"""Wrapper round sim/handover/eval/run.py: same loop, scenes of test "in" (demo range) or "out".

  HANDOVER_SCENE=room python run_eval.py TEST <run.py arguments>      TEST = in | out
  HANDOVER_SCENE=room python run_eval.py show                        print the bottle places of both tests

"out" draws the bottle inside the cells E2 was generated from (data_pos_1224/places.json, sim/handover/outside.py).
The box pose of a seed is the same in both tests.
"""
import json
import os
import sys
from pathlib import Path

REPO = Path(__import__('os').path.expandvars('$WORK_ROOT/aiworker_robot'))
PLACES = Path(__import__('os').path.expandvars('$FT_ROOT/data_pos_1224/places.json'))
sys.dont_write_bytecode = True
sys.path[:0] = [str(REPO / 'sim'), str(REPO / 'sim/handover/eval')]

from handover import gl  # noqa: E402

ENV = dict(os.environ)  # before gl.setup hides the GPU: the policy process needs it
gl.setup()  # must run before mujoco is imported
from handover import sampling  # noqa: E402
from handover.eval import scenes  # noqa: E402
import run  # noqa: E402

TEST = sys.argv.pop(1)
inside_scene = scenes.eval_scene


def outside_scene(seed):
    region = json.loads(PLACES.read_text())
    return {**inside_scene(seed), 'bottle_xy': sampling.from_cells(region['cells'], region['cell_m'], seed)}


def show():
    hull = [tuple(p) for p in json.loads(PLACES.read_text())['real']['hull']]
    for name, make in (('in', inside_scene), ('out', outside_scene)):
        places = [make(seed)['bottle_xy'] for seed in range(90000, 90050)]
        inside = sum(sampling.inside(p, hull) for p in places)
        xs, ys = zip(*places)
        print(name, 'inside real hull %d/50' % inside, 'x', min(xs), max(xs), 'y', min(ys), max(ys))


# parts started by --jobs must run this file again, with the test name
spawn = run.subprocess.Popen


def popen(command, *args, **kwargs):
    if len(command) > 1 and command[1] == run.__file__:
        command = [command[0], str(Path(__file__).resolve()), TEST, *command[2:]]
    return spawn(command, *args, **kwargs)


if TEST == 'show':
    show()
else:
    if TEST == 'out':
        scenes.eval_scene = outside_scene
    run.__file__ = str(Path(run.__file__).resolve())
    run.subprocess.Popen = popen
    run.ORIGINAL_ENV = ENV
    run.main()
