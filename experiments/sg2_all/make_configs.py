"""Configs for SmolVLA with state hiding on the merged trimmed set sg2_bin_all: the recipe of runs/sd_smolvla (sg2_v6/sd_smolvla.json:
frozen vision encoder, expert only + state projection trained, batch 16, image transforms on, no LoRA, the policy's own lr preset),
8000 steps, seeds 1001 and 1002, no eval split (the 8 held-out v5 episodes are not in the set; they are probed with eval.sh).
Checkpoints: only the steps in SAVE_STEPS (chain_all.sh), save_freq is a fallback. Also a 20-step smoke config.
Run: python make_configs.py
"""
import json

FT = __import__('os').path.expandvars('$FT_ROOT')
D = FT + '/sg2_all/'
TEMPLATE = FT + '/sg2_v6/sd_smolvla.json'
DATA = FT + '/data_all/lerobot/sg2_bin_all'
RUNS = {'all_sd_smolvla_s1': 1001, 'all_sd_smolvla_s2': 1002, 'smoke_all_sd_smolvla': 1000}


def config(name, seed):
    cfg = json.load(open(TEMPLATE))
    cfg['dataset'].update(repo_id='local/sg2_bin_all', root=DATA, episodes=None, eval_split=0.0)
    cfg.update(output_dir='%s/runs/%s' % (FT, name), job_name=name, seed=seed, steps=8000, eval_steps=0, save_freq=1000, log_freq=20)
    if name.startswith('smoke'):
        cfg.update(steps=20, log_freq=1, save_freq=20)
    return cfg


for name, seed in RUNS.items():
    cfg = config(name, seed)
    json.dump(cfg, open(D + name + '.json', 'w'), indent=2)
    print('wrote', name, 'steps', cfg['steps'], 'seed', cfg['seed'], 'batch', cfg['batch_size'])
