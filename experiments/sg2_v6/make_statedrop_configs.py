"""Configs for the state-hiding runs: SmolVLA (3000 steps) and pi0.5 LoRA (5000 steps) on the original v5 data, same recipes as
smolvla_sg2_bin_v5 and pi05_sg2_bin_v6_lora. Run: python make_statedrop_configs.py"""
import json

FT = __import__('os').path.expandvars('$FT_ROOT')
D = FT + '/sg2_v6/'
FAMILIES = (('smolvla_sg2_bin_v5', 'smoke_smolvla', 'sd_smolvla', 3000, 500), ('pi05_sg2_bin_v6_lora', 'smoke_v6', 'sd_pi05lora', None, None))
for real, smoke, short, steps, every in FAMILIES:
    for template, name, is_smoke in ((smoke, 'smoke_' + short, True), (real, short, False)):
        cfg = json.load(open(D + template + '.json'))
        cfg['output_dir'] = '%s/runs/%s' % (FT, name)
        cfg['job_name'] = name
        if steps and not is_smoke:
            cfg['steps'], cfg['eval_steps'], cfg['save_freq'] = steps, every, every
        json.dump(cfg, open(D + name + '.json', 'w'), indent=2)
        print('wrote', name, cfg['steps'], cfg['batch_size'])
