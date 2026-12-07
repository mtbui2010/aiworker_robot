"""Real run of pick and place on the FAKE arm of the tests (no robot, no sim, no network, no detector server).

Usage: PYTHONPATH=<this repo>:<robot_body>:<robot_agent> python docs/explain/tools/pick_place_demo.py
Each case has a PREDICTION written from reading pick.py / _grasp.py before the run; the script runs the case with the
repo's own skills and prints prediction, result and match. Used by docs/explain/14_pick_and_place.md.
"""
import sys
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tests'))  # the fake arm lives next to the tests

import offline_guard  # noqa: F401, E402  (first: nothing here may reach a service)
from fake_arm import CLOSED_RAD, HOLD_RAD, FakeArm  # noqa: E402

from aiworker_robot.configs import tasks  # noqa: E402
from aiworker_robot.skills import _grasp, _places, _robot_data, _stance  # noqa: E402
from aiworker_robot.skills import pick as pick_module  # noqa: E402
from aiworker_robot.skills.pick import pick, place  # noqa: E402

CUBE = [0.68, 0.22, 0.74]    # where the fake scene puts the cube (x, y, z of its centre); left side
BLOCK = [0.82, -0.30, 0.77]  # the heavy block, right side
ITEMS = {'pick_cube': CUBE, 'pick_block': BLOCK}
SHOWN = []                   # (case, matched) so the last line can count


def report(case, prediction, result, matched):
    """Print one case: what was predicted, what happened, and whether they agree."""
    SHOWN.append((case, matched))
    print('--- %s' % case)
    print('prediction: %s' % prediction)
    print('result    : %s' % result)
    print('match     : %s' % ('yes' if matched else 'NO - prediction was wrong'))


def movels(robot):
    """The (x, y, z, ry) of every straight-line move, in order."""
    return [(c[2][0], c[2][1], c[2][2], c[2][4]) for c in robot.motions if c[0] == 'movel']


def fresh(items=None, holding=None):
    """A fake arm with the scene items; `holding` = 'left' puts something between the left fingers."""
    robot = FakeArm(items or ITEMS)
    robot.install(CASE)
    if holding:
        robot.gripper[holding] = HOLD_RAD
    return robot


class _Case:
    """Minimal stand-in for a TestCase: FakeArm.install only needs addCleanup."""

    def __init__(self):
        self.cleanups = []

    def addCleanup(self, func):
        self.cleanups.append(func)

    def done(self):
        while self.cleanups:
            self.cleanups.pop()()


CASE = _Case()


def case_pick_cube():
    robot = fresh()
    out = pick(inputs='cube')
    names = [c[0] if c[0] != 'grip' else 'grip ' + c[2] for c in robot.calls]
    expected = ['find', 'joints', 'movej', 'grip open', 'movel', 'movel', 'grip close', 'movel', 'joints']
    heights = [m[2] for m in movels(robot)]
    report('pick cube, left side',
           'calls %s; tool z 0.84 (0.10 above), 0.74 (the cube centre: top 0.02 < finger depth 0.035, no raise), 0.84; arm left'
           % ' > '.join(expected),
           'isdone=%s arm=%s pitch=%s; calls %s; z %s' % (out['isdone'], out['arm'], out['pitch_deg'], ' > '.join(names), heights),
           names == expected and heights == [0.84, 0.74, 0.84] and out['arm'] == 'left')
    CASE.done()


def case_pick_block():
    robot = fresh()
    out = pick(inputs='block')
    heights = [m[2] for m in movels(robot)]
    report('pick block (0.6 kg, declares grasp_depth_m 0.015)',
           'grasp point = centre + (0.05 - 0.015) = 0.805, above 0.905; right arm (y < 0)',
           'arm=%s z %s' % (out['arm'], heights), heights == [0.905, 0.805, 0.905] and out['arm'] == 'right')
    CASE.done()


def case_pitch_retry():
    robot = fresh()
    # the way down is refused ("unreachable") for the straight-down gripper and the 30 deg tilt only
    robot.fail = lambda call: 'no joint solution' if call[0] == 'movel' and call[2][2] == 0.74 and call[2][4] in (0.0, -30.0) else None
    # a refusal needs a code to be tried again; the fake gives none, which counts as "" (may move on)
    out = pick(inputs='cube')
    report('pick cube, the way down refused at pitch 0 and 30',
           'tilts 0, 30 refused, 45 works: pitch_deg 45; after each refusal the arm goes back above',
           'isdone=%s pitch_deg=%s; moves (ry): %s' % (out['isdone'], out.get('pitch_deg'), [m[3] for m in movels(robot)]),
           out['isdone'] and out['pitch_deg'] == 45.0)
    CASE.done()


def case_fault_stops():
    robot = fresh()
    robot.fail = lambda call: 'driver fault' if call[0] == 'movel' and call[2][2] == 0.74 else None
    robot.fail_code = None
    original = robot._run

    def run(call):
        out = original(call)
        if not out['isdone']:
            out['code'] = 'hw_fault'  # a hardware fault is not a reason to try another tilt
        return out
    robot._run = run
    out = pick(inputs='cube')
    moves = len(robot.motions)
    report('pick cube, the way down ends with hw_fault',
           'ends at once with code hw_fault; no more motion after the failed move (4 motions: ready, open, above, down)',
           'isdone=%s code=%s; motions=%d; msg: %s' % (out['isdone'], out['code'], moves, out['msg'][:90]),
           (not out['isdone']) and out['code'] == 'hw_fault' and moves == 4)
    CASE.done()


def case_empty_hand():
    robot = fresh()
    robot.close_stops_at = CLOSED_RAD  # the fingers close on nothing
    with mock.patch.object(pick_module.time, 'sleep'):  # skip the 4 s hold check
        out = pick(inputs='cube')
    finds = [c for c in robot.calls if c == ('find',)]
    report('pick cube, the hand closes on nothing',
           'a first miss, then one more try with a new find (trials 2): 2 finds, code grasp_failed',
           'isdone=%s code=%s; finds=%d' % (out['isdone'], out['code'], len(finds)),
           (not out['isdone']) and out['code'] == 'grasp_failed' and len(finds) == 2)
    CASE.done()


def case_place_point():
    robot = fresh(holding='left')
    out = place(inputs='cube>>0.7,0.1,0.8')
    poses = movels(robot)
    report('place cube at x,y,z = 0.7, 0.1, 0.8 (gripper tilted 45 deg)',
           'tool z = 0.8 + 0.01 clearance = 0.81 (the cube was gripped at its centre), above 0.91; x shifted by 0.012*sin45 = 0.0085',
           'isdone=%s target=%s moves %s' % (out['isdone'], out.get('target'), poses),
           poses[1][:3] == (0.7085, 0.1, 0.81))
    CASE.done()


def case_place_named():
    robot = fresh(holding='left')
    with mock.patch.object(_places, 'declared', return_value=tasks.ENV):
        out = place(inputs='cube>>left bench spot')
    poses = movels(robot)
    report('place cube on "left bench spot" (surface z 0.72)',
           'centre z = 0.72 + 0.02 = 0.74; tool z 0.75; y 0.32; x 0.68 + 0.0085 = 0.6885',
           'isdone=%s target=%s moves %s' % (out['isdone'], out.get('target'), poses),
           poses[1][:3] == (0.6885, 0.32, 0.75) and out['target'] == [0.68, 0.32, 0.74])
    CASE.done()


def case_unknown_place():
    robot = fresh(holding='left')
    with mock.patch.object(_places, 'declared', return_value=tasks.ENV):
        out = place(inputs='cube>>nowhere')  # not an ENV entry: place then looks for an object of that name
    report('place cube at an unknown name',
           'refused before any motion (no motion call)',
           'isdone=%s motions=%d; msg: %s' % (out['isdone'], len(robot.motions), out['msg'][:80]),
           (not out['isdone']) and not robot.motions)
    CASE.done()


def case_two_centimetres():
    """pick trusts the found centre: a find that is 2 cm off moves every commanded point by 2 cm."""
    robot = fresh()
    pick(inputs='cube')
    exact = movels(robot)[1]
    CASE.done()
    robot = fresh({'pick_cube': [CUBE[0], CUBE[1] + 0.02, CUBE[2]]})  # the find is 2 cm off along y
    pick(inputs='cube')
    shifted = movels(robot)[1]
    report('find 2 cm off along y',
           'the way-down point moves by exactly +0.02 in y, nothing else (no correction on the way)',
           'exact %s, 2 cm off %s' % (exact[:3], shifted[:3]),
           round(shifted[1] - exact[1], 4) == 0.02 and shifted[0] == exact[0] and shifted[2] == exact[2])
    CASE.done()


def case_stance():
    """The stance planner is plain data in, plain steps out (no robot needed)."""
    data = _grasp.facts()
    stance, pose = data['stance'], _robot_data.pose(data['stance']['pose'])
    lift_only = {'lift_joint': -0.2}  # a state that reports no arm joint at all
    only = _stance.plan(lift_only, pose, stance, [])
    # first prediction (wrong, see the page): "raise, both arms, lower"; an arm that reports no joint counts as in pose
    report('stance plan when the state has only the lift (-0.2)',
           'no arm joint is reported, so no arm is judged out of pose: raise to 0.0, lower to -0.5, no movej',
           'steps %s' % only, only == [('lift', 0.0), ('lift', -0.5)])
    state = {'lift_joint': -0.2}  # arms elsewhere: every joint of the pose is reported 0.5 rad away from it
    state.update({name: value + 0.5 for name, value in pose.items() if name.startswith('arm_')})
    steps = _stance.plan(state, pose, stance, [])
    held = _stance.plan(state, pose, stance, ['left'])
    report('stance plan from lift -0.2 (travel 0.0, pick -0.5)',
           'raise to 0.0, move both arms to pick_ready, lower to -0.5; with the left hand full, only the right arm moves',
           'free %s; left full %s' % (steps, held),
           steps == [('lift', 0.0), ('movej', 'left'), ('movej', 'right'), ('lift', -0.5)]
           and held == [('lift', 0.0), ('movej', 'right'), ('lift', -0.5)])


def slack_table():
    """Per object: the room each side of the open gripper, in mm, and whether it is above 20 mm."""
    data = _grasp.facts()
    print('--- room for a 2 cm error along the finger axis y (open gripper %.1f mm wide)' % (data['gripper_max_width_m'] * 1000))
    print('prediction: (107.6 - width) / 2 mm each side: cube 33.8, cylinder/block/blue box 23.8, red cylinder 28.8; tote/load refused')
    rows = []
    for name, obj in data['objects'].items():
        slack = (data['gripper_max_width_m'] - obj['width_m']) / 2 * 1000
        graspable = obj['width_m'] < data['gripper_max_width_m']
        rows.append((name, obj['width_m'] * 1000, slack, graspable))
        print('result    : %-16s width %5.1f mm  room per side %6.1f mm  %s' % (
            name, obj['width_m'] * 1000, slack, 'above 20 mm' if slack > 20 else ('below 20 mm' if graspable else 'wider than the gripper: refused')))
    good = {n: round(s, 1) for n, _, s, g in rows if g}
    matched = good['pick_cube'] == 33.8 and good['pick_block'] == 23.8 and good['pick_red_cyl_1'] == 28.8
    SHOWN.append(('slack', matched))
    print('match     : %s' % ('yes' if matched else 'NO'))


def pitch_shift_table():
    """The forward shift of the tool point per tilt: pad_offset * sin(pitch)."""
    data = _grasp.facts()
    print('--- forward shift of the tool point so the pads (12 mm behind it) meet the object')
    print('prediction: 0, 6.0, 8.5, 10.4, 11.6 mm for 0, 30, 45, 60, 75 deg')
    shifts = []
    for pitch in data['pitch_deg_candidates']:
        point = _grasp.over_pads([0.7, 0.2, 0.74], _grasp.tool_down(pitch), data['pad_offset_m'])
        shifts.append(round((point[0] - 0.7) * 1000, 1))
    print('result    : %s mm' % shifts)
    matched = shifts == [0.0, 6.0, 8.5, 10.4, 11.6]
    SHOWN.append(('shift', matched))
    print('match     : %s' % ('yes' if matched else 'NO'))


def main():
    for case in (case_pick_cube, case_pick_block, case_pitch_retry, case_fault_stops, case_empty_hand,
                 case_place_point, case_place_named, case_unknown_place, case_stance, case_two_centimetres):
        case()
    slack_table()
    pitch_shift_table()
    wrong = [name for name, ok in SHOWN if not ok]
    print('=== %d cases, %d predictions wrong%s' % (len(SHOWN), len(wrong), (': ' + ', '.join(wrong)) if wrong else ''))



if __name__ == '__main__':
    main()
