"""Co-training set with the 3D-room sim episodes: the 78 real training episodes, then the 200 room episodes; two configs."""
import json

import build_cotrain as B

SIM = B.FT / 'data_room_1224/lerobot/sg2_sim_bin_room'
OUT = B.FT / 'data_room_1224/lerobot/sg2_cotrain_room'


def main():
    if not (OUT / 'meta/info.json').exists():
        B.aggregate_datasets(repo_ids=['local/sg2_1223_train', 'local/sg2_sim_bin_room'], aggr_repo_id='local/sg2_cotrain_room',
                             roots=[B.REAL, SIM], aggr_root=OUT)
    info = json.loads((OUT / 'meta/info.json').read_text())
    print('episodes', info['total_episodes'], 'frames', info['total_frames'])
    for seed in (1, 2):
        cfg = json.loads((B.HERE / ('smolvla_1223_s%d.json' % seed)).read_text())      # the real-only run of this seed
        name = 'smolvla_room_s%d' % seed
        cfg['dataset'].update(repo_id='local/sg2_cotrain_room', root=str(OUT))
        cfg.update(output_dir=str(B.HERE / 'runs' / name), job_name=name)
        (B.HERE / (name + '.json')).write_text(json.dumps(cfg, indent=2))
        print('wrote', name, 'steps', cfg['steps'], 'seed', cfg['seed'])


if __name__ == '__main__':
    main()
