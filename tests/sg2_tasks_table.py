"""The three scene tasks (find, pick, place) of every item on the SG2 in MuJoCo, with measured numbers (docs/sg2_buttons.md).

The real service on MujocoLink, real physics in real time, the very skills of the dashboard; the camera shots go through GET /rgbd
and the detector is the segmentation stand-in of tests/sg2_vision.py. For each case the world is put back as it started.
    python tests/sg2_tasks_table.py --json out.json --doc docs/sg2_buttons.md
Needs the sim python (mujoco), robot_agent and the robot model. Nothing here can touch a robot.
"""
import offline_guard  # noqa: F401, I001  (first: nothing may reach a running sim)
import argparse
import json
import math
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helpers next to the tests
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # aiworker_robot, when run as a script

import sg2_sim_buttons  # noqa: E402

START, END = '<!-- tasks:start -->', '<!-- tasks:end -->'  # the part of the doc this script writes
LEFT_SPOT = (0.68, 0.32)  # the place `left bench spot` of configs/tasks.py (x, y of the surface point)
LEFT_SPOT_TEXT = '%g,%g,%.4f'  # place::x,y,z: where the CENTRE of the held item ends up (the dashboard's place_left button form)
# (label, item name, body, where the test puts it first: None = where the scene spawns it)
CASES = (
    ('cube', 'cube', 'pick_cube', None),
    ('cylinder', 'cylinder', 'pick_cylinder', None),
    ('block (spawn place 0.82, 0.30)', 'block', 'pick_block', None),
    ('block (put at 0.90, 0.30, past the reach)', 'block', 'pick_block', (0.90, 0.30)),
)


class Cleanups:
    """What FakeDetector.install(test) needs of a test: addCleanup."""

    def __init__(self):
        self.calls = []

    def addCleanup(self, call):
        self.calls.append(call)

    def run(self):
        while self.calls:
            self.calls.pop()()


def timed(call, *args, **kwargs):
    """(result, seconds) of one skill call."""
    started = time.monotonic()
    result = call(*args, **kwargs)
    return result, round(time.monotonic() - started, 1)


def run_case(service, label, name, body, put_at):
    """The three tasks of one item; a dict of what was measured."""
    from fake_detector import FakeDetector  # noqa: PLC0415
    from sg2_vision import position, put, segmentation_detector  # noqa: PLC0415
    from aiworker_robot.skills.find import find  # noqa: PLC0415
    from aiworker_robot.skills.pick import pick, place  # noqa: PLC0415

    service.reset('ready', armed=True)
    world, cleanups = service.world, Cleanups()
    FakeDetector(segmentation_detector(world)).install(cleanups)
    try:
        if put_at:
            put(world, body, *put_at)
        time.sleep(1.5)  # the item settles on the bench (a spawned one drops the last 2 cm), so the start is where it rests
        start = position(world, body)
        row = {'label': label, 'start': [round(v, 3) for v in start]}
        found, row['find_s'] = timed(find, inputs=name)
        row['find_ok'] = bool(found['isdone'])
        if found['isdone']:
            row['find_error_mm'] = round(1000 * math.dist(found['ins'][name]['loc_3d'], start), 1)
        picked, row['pick_s'] = timed(pick, inputs=name)
        row['pick_ok'], row['pick_msg'] = bool(picked['isdone']), picked['msg']
        time.sleep(4.0)  # still held a few seconds later
        row['rise_cm'] = round(100 * (position(world, body)[2] - start[2]), 1)
        if picked['isdone']:
            placed, row['place_s'] = timed(place, inputs=LEFT_SPOT_TEXT % (LEFT_SPOT + (start[2],)))  # standing on the bench like before
            row['place_ok'], row['place_msg'] = bool(placed['isdone']), placed['msg']
            time.sleep(1.5)
            end = position(world, body)
            row['place_error_mm'] = round(1000 * math.dist(end[:2], LEFT_SPOT), 1)
            row['end_z_above_start_mm'] = round(1000 * (end[2] - start[2]), 1)
            row['hand_open'] = service.joints()['gripper_l_joint1'] < 0.1
        return row
    finally:
        cleanups.run()


def markdown(rows):
    """The table (one row per case) and its reading, as the text between START and END."""
    lines = [START, '', 'Each task on the SG2 sim, the world put back before each item, the left hand; the detector is the segmentation stand-in',
             '(`tests/sg2_vision.py`), the camera shot is the service\'s `GET /rgbd` of the head camera after `find` tilted the head down 35 degrees.',
             'Made by `python tests/sg2_tasks_table.py --json out.json --doc docs/sg2_buttons.md` (seconds are wall clock: the physics runs in real time).',
             '', "| item (start x, y, z m) | find: error mm (s) | pick: done, rise after 4 s (s) | place at x 0.68, y 0.32 at the item's own resting height: error mm, height above start mm (s) |",
             '|---|---|---|---|']
    for row in rows:
        find = 'NOT found' if not row['find_ok'] else '%.1f (%.0f)' % (row['find_error_mm'], row['find_s'])
        pick = '%s, %+.1f cm (%.0f)' % ('yes' if row['pick_ok'] else 'NO', row['rise_cm'], row['pick_s'])
        if not row['pick_ok']:
            pick += ': ' + row['pick_msg'][:140]
        if 'place_ok' not in row:
            place = 'not tried (nothing in the hand)'
        elif not row['place_ok']:
            place = 'NO: ' + row['place_msg'][:140]
        else:
            place = '%.1f, %+.1f, hand %s (%.0f)' % (row['place_error_mm'], row['end_z_above_start_mm'], 'open' if row['hand_open'] else 'CLOSED',
                                                    row['place_s'])
        lines.append('| %s (%.2f, %.2f, %.2f) | %s | %s | %s |' % ((row['label'],) + tuple(row['start']) + (find, pick, place)))
    return '\n'.join(lines + ['', END])


def write_doc(path, rows):
    """Put the table between the two markers of the doc; the markers are added at the end the first time."""
    text = Path(path).read_text()
    block = markdown(rows)
    if START in text and END in text:
        head, rest = text.split(START, 1)
        text = head + block + rest.split(END, 1)[1]
    else:
        text = text.rstrip('\n') + '\n\n## The scene tasks on the SG2 sim\n\n' + block + '\n'
    Path(path).write_text(text)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--json', help='write the raw results here')
    parser.add_argument('--doc', help='put the table into this markdown file between the tasks markers')
    parser.add_argument('--only', default='', help='comma separated item labels (cube, cylinder)')
    parser.add_argument('--from-json', help='do not run: read the rows of an earlier run from this file (to write --doc again)')
    args = parser.parse_args(argv)
    if args.from_json:  # only the doc is written
        write_doc(args.doc, json.loads(Path(args.from_json).read_text()))
        return 0
    if not sg2_sim_buttons.READY:
        print('needs the sim python (mujoco) and sim/scripts/fetch_models.sh')
        return 1
    service = sg2_sim_buttons.SimService()
    rows = []
    try:
        for label, name, body, put_at in CASES:
            if args.only and not any(label.startswith(part) for part in args.only.split(',')):
                continue
            rows.append(run_case(service, label, name, body, put_at))
            print(json.dumps(rows[-1]), flush=True)
    finally:
        service.close()
    if args.json:
        Path(args.json).write_text(json.dumps(rows, indent=1))
    if args.doc:
        write_doc(args.doc, rows)
    return 0


if __name__ == '__main__':
    sys.exit(main())
