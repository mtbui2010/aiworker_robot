"""Configs for the state-hiding LEVEL search: the same recipe as sd_smolvla / sd_pi05lora (hide probability 0.5) with other probabilities.
The probability is not in the config: stage_statedrop.sh reads STATE_DROP_P. Run: python make_statedrop_levels.py"""
import json

D = __import__('os').path.expandvars('$FT_ROOT/sg2_v6/')
FT = __import__('os').path.expandvars('$FT_ROOT')
# (template name without smoke_ prefix, new name prefix, levels in percent)
FAMILIES = (('sd_smolvla', 'sd_smolvla_p', (25, 75, 100)), ('sd_pi05lora', 'sd_pi05lora_p', (25, 75)))
for base, prefix, levels in FAMILIES:
    for level in levels:
        for template, name in (('smoke_' + base, 'smoke_%s%d' % (prefix, level)), (base, '%s%d' % (prefix, level))):
            cfg = json.load(open(D + template + '.json'))
            cfg['output_dir'] = '%s/runs/%s' % (FT, name)
            cfg['job_name'] = name
            if 'pi05' in base and not template.startswith('smoke_'):
                # pi0.5 runs at 4.8 s/step: 3500 steps fit the 5 h cap (the 5000-step run of sd_pi05lora is cut by it at about step 3700)
                cfg['steps'], cfg['eval_steps'], cfg['save_freq'] = 3500, 500, 500
            json.dump(cfg, open(D + name + '.json', 'w'), indent=2)
            print('wrote', name, cfg['steps'], cfg['batch_size'])
