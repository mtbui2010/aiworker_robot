"""Compare the meta of the two sources (features, fps, robot) and show the episode-table columns used to find the video frames.

usage: check_meta.py
"""
from lerobot.datasets.lerobot_dataset import LeRobotDatasetMetadata

from measure import SOURCES


def main():
    metas = {name: LeRobotDatasetMetadata('local/' + name, root=root) for name, root in SOURCES.items()}
    a, b = metas['v4'], metas['v5']
    print('fps', a.fps, b.fps, '| robot', a.robot_type, b.robot_type, '| episodes', a.total_episodes, b.total_episodes)
    print('feature names equal:', list(a.features) == list(b.features))
    for key in a.features:
        fa, fb = a.features[key], b.features.get(key)
        same = fb is not None and fa['dtype'] == fb['dtype'] and list(fa['shape']) == list(fb['shape']) and fa.get('names') == fb.get('names')
        print('  %-28s %-8s %-16s %s' % (key, fa['dtype'], fa['shape'], 'same' if same else 'DIFFERENT: %s' % fb))
    for name, m in metas.items():
        print(name, 'tasks:', list(m.tasks.index), '| video keys', m.video_keys)
    print('episode columns:', [c for c in a.episodes.column_names if 'head' in c or c in ('episode_index', 'length', 'tasks')])
    print('v5 ep 3 head:', {c: a.episodes[3][c] for c in a.episodes.column_names if 'head' in c})


if __name__ == '__main__':
    main()
