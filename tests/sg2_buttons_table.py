"""Turns the raw results of `python tests/sg2_sim_buttons.py --json out.json` into the table of docs/sg2_buttons.md.

    python tests/sg2_buttons_table.py out.json docs/sg2_buttons.md

Every cell is what the button said, short; the verdict is GREEN when the button does what it is for from the starting
states, GREEN (by design) when the only refusals are the ones the robot must make (a limit, the reach), RED otherwise.
"""
import json
import re
import sys
from pathlib import Path

STARTS = ('ready', 'pick_ready', 'work_ready')
# (pattern in the message, what it means): refusals that are the safety layer or the geometry doing its job
BY_DESIGN = (
    (re.compile(r'is outside \['), 'at its limit: a target past a joint limit is refused'),
    (re.compile(r'waypoint \d+/\d+ is unreachable|no joint values reach'), 'out of reach: the line leaves the arm\'s workspace from a straight arm'),
    (re.compile(r'first waypoint of the line is already beyond the step limit'),
     'singular: a straight arm (ready) needs more than one joint step for the first 5 mm; go to pick ready or work ready first'),
)
READ_ONLY = ('safety_arm', 'safety_disarm', 'safety_stop', 'safety_status', 'l_joints', 'r_joints', 'l_pose', 'r_pose')


def short(press):
    """One cell: the outcome of a press and how long it took."""
    msg = press['msg'].replace('|', '/')
    if press['done']:
        return 'done (%s s)' % press['seconds'] if press['motion'] != 'nothing moved' else 'done, nothing moved'
    return 'NOT done: ' + (msg if len(msg) < 150 else msg[:147] + '...')


def design_note(press):
    """The by-design meaning of a failed press, or ''."""
    for pattern, note in BY_DESIGN:
        if pattern.search(press['msg']):
            return note
    return ''


def verdict_of(button_id, row):
    """(verdict, note) of one button from its four presses."""
    read_only = button_id in READ_ONLY
    disarmed_refused = not row['disarmed']['done'] and 'disarmed' in row['disarmed']['msg']
    if read_only and row['disarmed']['done'] and all(row[start]['done'] for start in STARTS):
        return 'GREEN', 'works disarmed and armed; moves nothing'
    if read_only:
        return 'RED', 'a read-only button failed'
    if not disarmed_refused:
        return 'RED', 'not refused while disarmed: ' + row['disarmed']['msg'][:100]
    notes = []
    for start in STARTS:
        press = row[start]
        if press['done']:
            continue
        note = design_note(press)
        if not note:
            return 'RED', 'from %s: %s' % (start, press['msg'][:140])
        notes.append('from %s: %s' % (start, note))
    return ('GREEN (by design)', '; '.join(notes)) if notes else ('GREEN', '')


def final_state(row):
    """The state after the press from `ready` (else from the first start that worked)."""
    for start in STARTS:
        if row[start]['done']:
            tools = row[start]['tools']
            return '%s; tool L %s R %s' % (row[start]['motion'], tools['left'], tools['right'])
    return 'refused: robot stays where it was'


def table(results):
    """The markdown table, one row per button, and the counts."""
    lines = ['| group | label | plan | disarmed | armed from ready | armed from pick_ready | armed from work_ready | final state (from first start that worked) | verdict |',
             '|---|---|---|---|---|---|---|---|---|']
    counts = {}
    for button_id, row in results.items():
        button = row['button']
        verdict, note = verdict_of(button_id, row)
        counts[verdict.split(' ')[0]] = counts.get(verdict.split(' ')[0], 0) + 1
        plan = button['plan'].replace('\n', ' + ').replace('|', '/')
        cells = [button['group'], button['label'], '`%s`' % plan, short(row['disarmed'])] + [short(row[start]) for start in STARTS]
        lines.append('| %s | %s | %s |' % (' | '.join(cells), final_state(row), verdict + (': ' + note if note else '')))
    return lines, counts


def main(source, target):
    results = json.loads(Path(source).read_text())
    lines, counts = table(results)
    head = ['# SG2 buttons on the SG2 sim', '',
            'Every button of `buttons_real.json` run through robot_agent\'s plan runner on the REAL service on `MujocoLink` (the SG2 in',
            'MuJoCo, real physics, real time), the skill table of the SG2 sim (`ROBOT=ffw_sg2`). Made by `python tests/sg2_sim_buttons.py --json out.json`',
            'and `python tests/sg2_buttons_table.py out.json docs/sg2_buttons.md`. Nothing here touched the robot.', '',
            'Starting states: **disarmed** (from `ready`), **armed** from `ready`, from `pick_ready`, from `work_ready` (the world is put back',
            'and the robot teleported to that pose before each press). A refusal is the service\'s own reason. Verdict counts: %s.'
            % ', '.join('%s %d' % item for item in sorted(counts.items())), '']
    Path(target).write_text('\n'.join(head + lines) + '\n')
    print(counts)


if __name__ == '__main__':
    main(*sys.argv[1:3])
