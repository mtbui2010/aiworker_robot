"""Co-training set: the 78 real training episodes (sg2_1223_train) followed by the 200 sim episodes; configs for two seeds.

usage: build_cotrain.py      writes data_sim_1223/lerobot/sg2_cotrain_1223 and smolvla_sim_s1.json / smolvla_sim_s2.json
"""
import json
from pathlib import Path

from lerobot.datasets.aggregate import aggregate_datasets

FT = Path(__import__('os').path.expandvars('$FT_ROOT'))
HERE = FT / 'sg2_1223'
REAL = FT / 'data_1223/lerobot/sg2_1223_train'
SIM = FT / 'data_sim_1223/lerobot/sg2_sim_bin_1223'
OUT = FT / 'data_sim_1223/lerobot/sg2_cotrain_1223'


def main():
    if not (OUT / 'meta/info.json').exists():
        aggregate_datasets(repo_ids=['local/sg2_1223_train', 'local/sg2_sim_bin_1223'], aggr_repo_id='local/sg2_cotrain_1223',
                           roots=[REAL, SIM], aggr_root=OUT)
    info = json.loads((OUT / 'meta/info.json').read_text())
    print('episodes', info['total_episodes'], 'frames', info['total_frames'])
    for seed in (1, 2):
        cfg = json.loads((HERE / ('smolvla_1223_s%d.json' % seed)).read_text())        # the real-only run of this seed
        name = 'smolvla_sim_s%d' % seed
        cfg['dataset'].update(repo_id='local/sg2_cotrain_1223', root=str(OUT))
        cfg.update(output_dir=str(HERE / 'runs' / name), job_name=name)
        (HERE / (name + '.json')).write_text(json.dumps(cfg, indent=2))
        print('wrote', name, 'steps', cfg['steps'], 'batch', cfg['batch_size'], 'seed', cfg['seed'])


if __name__ == '__main__':
    main()
