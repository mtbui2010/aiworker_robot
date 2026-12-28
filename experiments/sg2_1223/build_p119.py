"""The 78 training demos of sg2_1223_train plus the lag-corrected policy episodes of 2026-12-28, as sg2_p119_train.

usage: build_p119.py      (sources are only read; the held-out set is not touched)
  data_p119/lerobot/sg2_bin_p119_policy   the policy episodes, exported like the 12-23 demos
  data_1223/lerobot/sg2_p119_train        the 78 demos, then the policy episodes, stills trimmed by the same rule
"""
import json
import os
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
TELEOP = Path(__import__('os').path.expandvars('$WORK_ROOT/robot_teleop'))
sys.path.insert(0, str(TELEOP))

import build_1223 as B  # noqa: E402
from robot_teleop import export as X  # noqa: E402

COPY = Path(__import__('os').path.expandvars('$WORK_ROOT/aiworker_data/vla_train/bin_green_bottle_261228_policy_lagfix'))
DATA = B.FT / 'data_p119'
NAME = 'sg2_bin_p119_policy'
OUT = 'sg2_p119_train'


def export_policy():
    """LeRobot dataset of the policy episodes, with the manifest of the 12-23 export."""
    (DATA / 'exports').mkdir(parents=True, exist_ok=True)
    if not (DATA / 'raw').exists():
        (DATA / 'raw').symlink_to(COPY / 'raw')
    manifest = json.loads((B.EXPORTS['new']).read_text())
    episodes = []
    for folder in sorted((COPY / 'raw').glob('*/ep_*')):
        ep_id = '%s/%s' % (folder.parent.name, folder.name)
        meta, streams = X.load_episode(COPY / 'raw', ep_id)
        first = X.first_data_time(meta, streams, float(meta['started_at']), 'leader', 'filtered')
        episodes.append(dict(id=ep_id, prompt=B.TASK, label='success', robot_mode=meta.get('robot_mode'),
                             trim_start_s=round(round(first, 2) + 0.01, 2), trim_end_s=None))
    manifest.update(name=NAME, episodes=episodes, note='policy episodes of 12-28 accepted by the operator, commands shifted')
    path = DATA / 'exports' / (NAME + '.json')
    path.write_text(json.dumps(manifest, indent=1))
    # the report is written last, so with it the export is complete and is not made again
    if not (DATA / 'exports' / (NAME + '.report.json')).exists():
        subprocess.run([sys.executable, str(TELEOP / 'tools/export_lerobot.py'), '--data', str(DATA),
                        '--manifest', str(path)], check=True)
    return path, DATA / 'lerobot' / NAME


def main():
    export, root = export_policy()
    B.SOURCES['policy'], B.EXPORTS['policy'] = root, export
    metas = {}
    for name, source in B.SOURCES.items():
        meta = B.LeRobotDatasetMetadata('local/' + source.name, root=source)
        ids = B.raw_ids(name)
        assert meta.total_episodes == len(ids), 'export skipped episodes: ' + name
        metas[name] = (meta, B.T.load(source), B.timestamps(source), ids)
    first = metas['v5'][0]
    features = {k: first.features[k] for k in B.USER_FEATURES}
    assert all(metas['policy'][0].features[k] == features[k] for k in B.USER_FEATURES), 'features differ'
    # the same demo episodes in the same order as sg2_1223_train, so the first 78 are that set again
    before = json.loads((B.DATA / 'mapping.json').read_text())['sg2_1223_train']
    picks = [(row['source'], row['old']) for row in before]
    picks += [('policy', episode) for episode in sorted(metas['policy'][1])]
    # mapping.json is written last: a set without it is an interrupted build, kept under another name
    partial = B.DATA / 'lerobot' / OUT
    if partial.exists() and not (DATA / 'mapping.json').exists():
        partial.rename(partial.with_name('%s.partial.%d' % (OUT, os.getpid())))
    rows = B.build(OUT, picks, metas, features, first.robot_type)
    assert [r['frames_after'] for r in rows[:len(before)]] == [r['frames_after'] for r in before], 'the demos differ'
    (DATA / 'mapping.json').write_text(json.dumps(rows, indent=1))
    print('[p119] %d episodes (%d demos, %d policy), %d frames' % (
        len(rows), len(before), len(rows) - len(before), sum(r['frames_after'] for r in rows)))


if __name__ == '__main__':
    main()
