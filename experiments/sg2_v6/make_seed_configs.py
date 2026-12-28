"""Seed repeats for SmolVLA, hidden state (hide probability 0.5, names sd_smolvla_sN) and not hidden (probability 0, names nh_smolvla_sN),
same recipe as sd_smolvla (3000 steps), seeds 1-3. The hiding probability comes from STATE_DROP_P (stage_statedrop.sh).
Run: python make_seed_configs.py"""
import json

D = __import__('os').path.expandvars('$FT_ROOT/sg2_v6/')
FT = __import__('os').path.expandvars('$FT_ROOT')
for prefix in ('sd_smolvla_s', 'nh_smolvla_s'):
    for seed in (1, 2, 3):
        for template, name in (('smoke_sd_smolvla', 'smoke_%s%d' % (prefix, seed)), ('sd_smolvla', '%s%d' % (prefix, seed))):
            cfg = json.load(open(D + template + '.json'))
            cfg['seed'] = 1000 + seed
            cfg['output_dir'] = '%s/runs/%s' % (FT, name)
            cfg['job_name'] = name
            json.dump(cfg, open(D + name + '.json', 'w'), indent=2)
print('wrote 6 runs + smoke configs, seeds 1001-1003')
