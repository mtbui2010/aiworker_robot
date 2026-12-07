"""A real run of `find` with a FAKE detector and made-up depth pictures: no robot, no server, no network.

Usage (from the repo root; robot_body must be importable):
    PYTHONPATH=.:tests:<folder of robot_body> python docs/explain/tools/find_demo.py
With one number (the box_threshold, e.g. 0.95) only case 1 runs, with that threshold. Each case prints what the detector was told to answer and what find made of it.
"""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]  # this repo
sys.path.insert(0, str(ROOT / 'tests'))  # the test helpers: fake detector, made-up depth pictures
import offline_guard  # noqa: E402,F401  (first: nothing here may reach a running sim)
from fake_arm import FakeArm  # noqa: E402
from fake_detector import FakeDetector, seen  # noqa: E402
from test_find_identity import BLOCK, CUBE, CYLINDER, coloured_shot  # noqa: E402
from test_locate3d import box_around  # noqa: E402

from aiworker_robot.configs import tasks  # noqa: E402
from aiworker_robot.skills import find as find_module  # noqa: E402
from aiworker_robot.skills._colour import share_of  # noqa: E402
from aiworker_robot.skills.find import find  # noqa: E402


class Bench(unittest.TestCase):
    """Only a holder for addCleanup: the fakes put themselves in and take themselves out through it."""

    def runTest(self):  # required by unittest, unused
        pass


def run_case(title, things, answers, inputs='cube', card=True, **settings):
    """One find: `things` = [(top, colour)] on the table, `answers` = {words: [(top, score)]} the detector boxes."""
    bench = Bench()
    detector = FakeDetector(lambda words, image: [seen(words, box_around(top), score)
                                                  for top, score in answers.get(words, [])]).install(bench)
    detector.thresholds.update(tasks.FIND_CONFIGS)  # the real FIND_CONFIGS of the robot
    detector.thresholds.update(settings)
    detector.declared = card
    FakeArm().install(bench)
    shot = coloured_shot(things)
    patches = [mock.patch.object(find_module._vision, 'rgbd_shot', lambda node=None, camera='head_cam': shot),
               mock.patch.object(find_module._vision, 'tilt_head', lambda pitch: None),  # no head to move
               mock.patch.dict(os.environ, AIWORKER_SCENE_URL='http://127.0.0.1:1')]  # never a real sim
    for patcher in patches:
        patcher.start()
    try:
        out = find(inputs=inputs)
    finally:
        for patcher in patches:
            patcher.stop()
        bench.doCleanups()
    print('--- %s' % title)
    print('  asked the detector %d time(s); isdone=%s code=%s' % (len(detector.calls), out['isdone'], out.get('code')))
    print('  msg: %s' % out['msg'])
    for name, entry in out.get('ins', {}).items():
        print('  %s -> loc_3d=%s score=%s body=%s' % (name, [round(v, 3) for v in entry['loc_3d']], entry['score'],
                                                       entry['body']))
    return out, detector, shot


def main():
    if len(sys.argv) > 1:  # exercise: `find_demo.py 0.95` runs only case 1 with that box_threshold
        run_case('1 the red cube, box_threshold %s' % sys.argv[1], [(CUBE, 'red')], {'red cube': [(CUBE, 0.9)]},
                 box_threshold=float(sys.argv[1]))
        return
    print('FIND_CONFIGS thresholds: box %s, text %s, trials %s' % (
        tasks.FIND_CONFIGS['box_threshold'], tasks.FIND_CONFIGS['text_threshold'], tasks.FIND_CONFIGS['trials']))
    run_case('1 the red cube is there and the detector boxes it', [(CUBE, 'red')], {'red cube': [(CUBE, 0.9)]})
    run_case('2 same box, but the cube is painted blue', [(CUBE, 'blue')], {'red cube': [(CUBE, 0.9)]})
    run_case('3 the detector boxes the 8 cm blue cylinder as "red cube"', [(CYLINDER, 'blue')],
             {'red cube': [(CYLINDER, 0.6)]})
    run_case('4 right box but score 0.2 is under box_threshold 0.25', [(CUBE, 'red')], {'red cube': [(CUBE, 0.2)]})
    run_case('5 nothing boxed: two pictures (trials 2)', [(CUBE, 'red')], {})
    run_case('6 three things, each wins its own name', [(CUBE, 'red'), (CYLINDER, 'blue'), (BLOCK, 'yellow')],
             {w: [(CUBE, 0.6), (CYLINDER, 0.5), (BLOCK, 0.4)] for w in ('red cube', 'blue cylinder', 'yellow block')},
             inputs='cube,cylinder,block')
    run_case('7 no `detector` card is declared', [(CUBE, 'red')], {'red cube': [(CUBE, 0.9)]}, card=False)
    run_case('8 box_threshold missing from FIND_CONFIGS', [(CUBE, 'red')], {'red cube': [(CUBE, 0.9)]},
             box_threshold=None)
    # the colour check alone: what share of the top pixels is red / blue
    bench = Bench()
    shot = coloured_shot([(CUBE, 'blue')])
    x0, y0, x1, y1 = (int(value) for value in box_around(CUBE))  # the pixel box of the cube
    pixels = [(u, v) for v in range(y0, y1) for u in range(x0, x1)]  # the whole box, as an easy sample
    print('--- 9 colour share of the same blue cube (%d pixels sampled)' % len(pixels))
    for colour, hues in tasks.FIND_CONFIGS['colour_hues_deg'].items():
        print('  share of %-6s %.2f' % (colour, share_of(shot, pixels, hues)))
    del bench


if __name__ == '__main__':
    main()
