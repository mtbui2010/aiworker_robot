"""`make bin-data-clean`: write a cleaned copy `<name>_clean` of raw bin episodes; the source is only read.

    python3 tools/bin_data_clean.py <dataset folder or name> [--out FOLDER] [--report] [--idle-s 1.0 ...]

Only accepted (DONE) episodes are read. The copy has the raw format of the demos (images hard-linked), so the Data tab and the
exporter use it unchanged. Every cleaned meta.json says under `clean` what was cut and why. The rules: aiworker_robot/data_clean.py.
"""
import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
for sibling, variable in (('robot_teleop', 'AIWORKER_ROBOT_TELEOP_DIR'), ('robot_agent', 'ROBOT_AGENT_DIR')):
    sys.path.append(os.environ.get(variable) or str(ROOT.parent / sibling))

from robot_agent.core import episodes  # noqa: E402  (the Data tab's reader: folder names and edit lists)
from robot_teleop import recorder_core  # noqa: E402  (the recorder: format of the raw episodes)

from aiworker_robot import data_clean  # noqa: E402
from aiworker_robot.urdf_kinematics import UrdfModel  # noqa: E402

URDF = ROOT / 'profile' / 'ffw_sg2' / 'ffw_sg2_follower.urdf'  # the model the training FK reads
NAME = re.compile(r'^[A-Za-z0-9_\-]{1,60}$')  # the Data tab's rule
SUFFIX = '_clean'
TRAIN_FPS = 15  # the rate the policies are trained at: the default rate of the cameras of the copy


def data_root():
    return Path(os.environ.get('AIWORKER_DATA_ROOT') or ROOT.parent / 'aiworker_data') / 'vla_train'


def clean_name(name):
    """`<name>_clean`, the name cut so that the whole passes the Data tab's rule."""
    return name[:60 - len(SUFFIX)].rstrip('_-') + SUFFIX


class Hands:
    def __init__(self):
        self.model = UrdfModel.from_file(URDF)

    def at(self, side, joints, lift):
        q = {'arm_%s_joint%d' % (side, i + 1): float(v) for i, v in enumerate(joints)}
        q['lift_joint'] = float(lift)
        return np.array(self.model.forward('end_effector_%s_link' % side, q)[0])


def lift_at(meta, z, stamps):
    return np.interp(stamps, z['body_t'], z['body'][:, meta['body_joints'].index('lift_joint')])


def load(folder, hands):
    """(meta, streams, data_clean.Episode) of one raw episode."""
    meta = json.loads((folder / 'meta.json').read_text())
    z = recorder_core.load_streams(folder)
    stamps, state = z['state_t'], z['state']
    lift = lift_at(meta, z, stamps)
    action = state.copy()
    for name, base in (('action_leader_l', 0), ('action_leader_r', 8)):
        if name in z:
            index = np.clip(np.searchsorted(z[name + '_t'], stamps, side='right') - 1, 0, len(z[name]) - 1)
            action[:, base:base + 8] = z[name][index]
    left = np.array([hands.at('l', row[0:7], h) for row, h in zip(state, lift)])
    right = np.array([hands.at('r', row[8:15], h) for row, h in zip(state, lift)])
    return meta, z, data_clean.Episode(stamps - float(meta['started_at']), state, action, lift, left, right)


def camera_rates(meta, z):
    """{camera: frames per second} of one episode."""
    out = {}
    for camera in (meta.get('cameras') or {}):
        t = z.get(camera + '_t')
        if t is not None and len(t) > 1:
            out[camera] = (len(t) - 1) / float(t[-1] - t[0])
    return out


def smooth_actions(meta, z, hands, rules):
    """Replace the leader streams of `z` by the smoothed ones; returns the largest change of a joint (rad)."""
    largest = 0.0
    for name in (meta.get('action_streams') or {}):
        if name not in z or not len(z[name]):
            continue
        side = 'l' if name.endswith('_l') else 'r'
        lift = lift_at(meta, z, z[name + '_t'])
        out = data_clean.smooth_arm(z[name + '_t'], z[name], lambda i, q: hands.at(side, q, lift[i]), rules.smooth_cm / 100.0)
        largest = max(largest, float(np.abs(out - z[name]).max()))
        z[name] = out
    return largest


def write(source, target, meta, z, cuts, fast, speed, camera_fps, record):
    """The cleaned episode in `target`: streams retimed, frames renumbered and hard-linked, meta updated, DONE last."""
    t0 = float(meta['started_at'])
    target.mkdir(parents=True)
    arrays, counts, masks = {}, {}, {}
    cameras = meta.get('cameras') or {}
    for key in z:
        if not key.endswith('_t'):
            continue
        name = key[:-2]
        since = z[key] - t0
        keep, new = data_clean.retime(since, cuts, fast, speed)
        if name in cameras:  # images and their two stamp arrays go together; numeric streams keep their rate
            keep[keep] = data_clean.thin_frames(new[keep], camera_fps)
        masks[name] = keep
        arrays[key] = t0 + new[keep]
        if name in z:
            arrays[name] = z[name][keep]
        if name + '_stamp' in z:  # the camera's own clock moves by the same amount
            arrays[name + '_stamp'] = z[name + '_stamp'][keep] - (since - new)[keep]
        counts[name] = int(keep.sum())
    for camera in cameras:
        (target / camera).mkdir()
        for new_index, old_index in enumerate(np.flatnonzero(masks.get(camera, []))):
            frame, copy = source / camera / ('%06d.jpg' % old_index), target / camera / ('%06d.jpg' % new_index)
            try:
                os.link(frame, copy)
            except OSError:  # another disk, or a file system without links
                shutil.copy2(frame, copy)
    np.savez(target / 'streams.npz', **arrays)
    if camera_fps:
        meta = dict(meta, fps=camera_fps)
    duration = float(meta.get('duration_s') or (z['state_t'][-1] - t0))
    end = float(data_clean.retime([duration], cuts, fast, speed)[1][0])
    events = meta.get('events') or []
    if events:
        times = data_clean.retime([e['t'] for e in events], cuts, fast, speed)[1]
        events = [dict(e, t=round(float(t), 3)) for e, t in zip(events, times)]
    meta = dict(meta, duration_s=round(end, 3), ended_at=round(t0 + end, 3), counts=counts, events=events, clean=record)
    (target / 'meta.json').write_text(json.dumps(meta, indent=1, ensure_ascii=False))
    shutil.copy2(source / 'DONE', target / 'DONE')


def trim_cuts(edit):
    """The operator's trim of the Data tab as cuts, so that the copy needs no trim."""
    if not edit:
        return []
    cuts = []
    if edit.get('trim_start_s'):
        cuts.append(data_clean.Cut('trim', 0.0, float(edit['trim_start_s'])))
    if edit.get('trim_end_s') is not None:
        cuts.append(data_clean.Cut('trim', float(edit['trim_end_s']), 1e9))
    return cuts


def clean(source, target, rules, camera_fps=TRAIN_FPS, report_only=False, only=None, out=print):
    """Clean every accepted episode of the dataset `source` into `target`; returns the totals."""
    hands = Hands()
    totals = {'episodes': 0, 'dropped': 0, 'seconds_in': 0.0, 'seconds_out': 0.0, 'refused': 0, 'cut_s': {}, 'drop_rules': {},
              'camera_hz': {}, 'camera_hz_after': {}}
    raw = source / 'raw'
    folders = [ep for day in sorted(raw.iterdir()) if episodes.DAY.match(day.name)
               for ep in sorted(day.iterdir()) if episodes.EP.match(ep.name) and recorder_core.is_done(ep)]
    for folder in folders:
        day, name = folder.parent.name, folder.name
        ident = '%s/%s' % (day, name)
        if only and ident not in only:
            continue
        totals['episodes'] += 1
        edit = episodes.load_edit(raw, day, name)
        meta, z, ep = load(folder, hands)
        for camera, rate in camera_rates(meta, z).items():
            totals['camera_hz'].setdefault(camera, []).append(rate)
        duration = float(meta.get('duration_s') or ep.t[-1])
        totals['seconds_in'] += duration
        plan = data_clean.plan_episode(ep, rules)
        if edit and edit.get('exclude'):
            plan.drop_rule, plan.drop = 'excluded', 'excluded on the Data tab'
        if plan.drop:
            totals['dropped'] += 1
            totals['drop_rules'][plan.drop_rule] = totals['drop_rules'].get(plan.drop_rule, 0) + 1
            out('%s %.1f s DROPPED: %s' % (ident, duration, plan.drop))
            continue
        cuts = data_clean.merged(plan.cuts + trim_cuts(edit))
        fast = data_clean.free_motion(ep, cuts) if rules.speed > 1.0 else []
        seconds = {}
        for cut in cuts:
            seconds[cut.rule] = seconds.get(cut.rule, 0.0) + max(min(cut.end, duration) - min(cut.start, duration), 0.0)
        end = float(data_clean.retime([duration], cuts, fast, rules.speed)[1][0])
        if fast:
            seconds['speed'] = duration - end - sum(seconds.values())
        for rule, value in seconds.items():
            totals['cut_s'][rule] = totals['cut_s'].get(rule, 0.0) + value
        totals['refused'] += len(plan.refused)
        totals['seconds_out'] += end
        for camera in (meta.get('cameras') or {}):  # the rate the copy will have
            since = z[camera + '_t'] - float(meta['started_at'])
            keep, new = data_clean.retime(since, cuts, fast, rules.speed)
            new = new[keep][data_clean.thin_frames(new[keep], camera_fps)]
            if len(new) > 1:
                totals['camera_hz_after'].setdefault(camera, []).append((len(new) - 1) / float(new[-1] - new[0]))
        flags = plan.flags + ['%s cut %.1f-%.1f s refused: %s' % (c.rule, c.start, min(c.end, duration), why) for c, why in plan.refused]
        note = ', '.join('%s %.1f s' % item for item in sorted(seconds.items())) or 'nothing cut'
        if not report_only:
            record = {'source': '%s/%s' % (source.name, ident), 'rules': {k: getattr(rules, k) for k in rules.names()},
                      'cuts': [{'rule': c.rule, 'start_s': round(c.start, 3), 'end_s': round(min(c.end, duration), 3)} for c in cuts],
                      'fast_spans_s': [[round(float(a), 3), round(float(b), 3)] for a, b in fast],
                      'refused': [{'rule': c.rule, 'start_s': round(c.start, 3), 'why': why} for c, why in plan.refused],
                      'flags': plan.flags}
            if rules.smooth_cm:  # smoothed after planning: the rules judged what was recorded
                record['smooth_max_rad'] = round(smooth_actions(meta, z, hands, rules), 4)
                note += ', smoothed (max %.3f rad)' % record['smooth_max_rad']
            record['camera_fps'] = camera_fps
            write(folder, target / 'raw' / day / name, meta, z, cuts, fast, rules.speed, camera_fps, record)
            if edit:  # the label, prompt and note of the operator go with the copy; the trim is already cut
                path = episodes.edits_path(target / 'raw', day, name)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps({k: v for k, v in edit.items() if k not in ('trim_start_s', 'trim_end_s')}, indent=1))
        out('%s %.1f -> %.1f s: %s%s' % (ident, duration, end, note, ''.join('; ' + f for f in flags)))
    return totals


def rate_line(name, before, after):
    """The last line of the report: the camera rates of the dataset, as recorded and in the copy."""
    cameras = ', '.join('%s %.1f -> %.1f Hz' % (camera, np.median(values), np.median(after.get(camera, [0])))
                        for camera, values in sorted(before.items()))
    return '%s: cameras %s; export at %d Hz' % (name, cameras or 'none', TRAIN_FPS)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('data', help='a dataset folder, or its name under aiworker_data/vla_train')
    parser.add_argument('--out', help='the new folder (default <name>_clean next to the source)')
    parser.add_argument('--report', action='store_true', help='only print what would be done; writes nothing')
    parser.add_argument('--episodes', help='only these, as day/ep_NNNN, comma separated')
    parser.add_argument('--camera-fps', type=int, default=TRAIN_FPS, help='rate of the cameras of the copy (0 = as recorded)')
    for name in data_clean.Rules.names():
        parser.add_argument('--' + name.replace('_', '-'), type=float, default=getattr(data_clean.Rules, name))
    args = parser.parse_args(argv)
    source = Path(args.data) if Path(args.data).is_dir() else data_root() / args.data
    source = source.resolve()
    if not (source / 'raw').is_dir():
        parser.error('no raw/ folder in %s' % source)
    target = Path(args.out).resolve() if args.out else source.parent / clean_name(source.name)
    if not NAME.match(target.name):
        parser.error('the new name must be letters, digits, _ and - only, at most 60: %r' % target.name)
    if target == source or source in target.parents:
        parser.error('the output must not be the source or inside it')
    if not args.report and target.exists():
        parser.error('%s exists already: give another --out, or move it away' % target)
    rules = data_clean.Rules(**{name: getattr(args, name) for name in data_clean.Rules.names()})
    if rules.speed < 1.0:
        parser.error('speed must be 1 (off) or above')
    if args.camera_fps < 0:
        parser.error('camera fps must be 0 (as recorded) or above')
    print('source %s\noutput %s' % (source, 'none (report only)' if args.report else target))
    only = set(args.episodes.split(',')) if args.episodes else None
    totals = clean(source, target, rules, args.camera_fps, args.report, only)
    print('%d episodes, %d dropped %s; kept %.0f of %.0f s; cut %s; %d cuts refused'
          % (totals['episodes'], totals['dropped'], totals['drop_rules'] or '', totals['seconds_out'], totals['seconds_in'],
             {k: round(float(v), 1) for k, v in sorted(totals['cut_s'].items())}, totals['refused']))
    print(rate_line(source.name if args.report else target.name, totals['camera_hz'], totals['camera_hz_after']))


if __name__ == '__main__':
    main()
