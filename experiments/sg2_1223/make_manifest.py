"""Export manifest of the 12-23 episodes, made like the v5 one (data_v5/exports/sg2_bin_v5_green.json): same action source,
cameras and wrist rotation, label success only, trim start = first time every stream has data (+10 ms, as v5), end = stream end.
data_1223/raw is a link to the read-only recordings; the exporter only reads it.

usage: make_manifest.py
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, __import__('os').path.expandvars('$WORK_ROOT/robot_teleop'))
from robot_teleop import export as X  # noqa: E402

FT = Path(__import__('os').path.expandvars('$FT_ROOT'))
RAW = Path(__import__('os').path.expandvars('$WORK_ROOT/aiworker_data/vla_train/bin_green_bottle_261223/raw'))
DATA = FT / 'data_1223'
NAME = 'sg2_bin_1223_green'
PROMPT = 'bin the green bottle'


def main():
    (DATA / 'exports').mkdir(parents=True, exist_ok=True)
    if not (DATA / 'raw').exists():
        (DATA / 'raw').symlink_to(RAW)
    manifest = json.loads((FT / 'data_v5/exports/sg2_bin_v5_green.json').read_text())
    episodes = []
    for folder in sorted((RAW / '2026-12-23').iterdir()):
        ep_id = '2026-12-23/' + folder.name
        meta, streams = X.load_episode(RAW, ep_id)
        if meta.get('label') != 'success':
            continue
        first = X.first_data_time(meta, streams, float(meta['started_at']), 'leader', 'filtered')
        episodes.append(dict(id=ep_id, prompt=PROMPT, label='success', robot_mode=meta.get('robot_mode'),
                             trim_start_s=round(round(first, 2) + 0.01, 2), trim_end_s=None))
    manifest.update(name=NAME, episodes=episodes, note='all 12-23 success episodes, made like sg2_bin_v5_green')
    path = DATA / 'exports' / (NAME + '.json')
    path.write_text(json.dumps(manifest, indent=1))
    print('wrote %s, %d episodes' % (path, len(episodes)))


if __name__ == '__main__':
    main()
