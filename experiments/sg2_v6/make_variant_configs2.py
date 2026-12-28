"""SmolVLA (frozen VLM) and pi0.5 LoRA configs on the three dataset variants, same recipes as smolvla_sg2_bin_v5 and
pi05_sg2_bin_v6_lora except fewer SmolVLA steps (its best eval loss was at step 2000). Run: python make_variant_configs2.py"""
import json

FT = __import__('os').path.expandvars('$FT_ROOT')
D = FT + '/sg2_v6/'
SMOL_STEPS, SMOL_EVERY = 3000, 500
# (template, smoke template, short name, steps, eval and save every)
FAMILIES = (('smolvla_sg2_bin_v5', 'smoke_smolvla', 'smolvla', SMOL_STEPS, SMOL_EVERY),
            ('pi05_sg2_bin_v6_lora', 'smoke_v6', 'pi05lora', None, None))

for variant in ('coords', 'mask', 'both'):
    state_dim = 16 if variant == 'mask' else 18
    for real, smoke, short, steps, every in FAMILIES:
        for template, name, is_smoke in ((smoke, 'smoke_%s_%s' % (short, variant), True), (real, '%s_%s' % (short, variant), False)):
            cfg = json.load(open(D + template + '.json'))
            cfg['dataset']['repo_id'] = 'local/sg2_bin_v5_green_' + variant
            cfg['dataset']['root'] = '%s/data_v5/lerobot/sg2_bin_v5_green_%s' % (FT, variant)
            cfg['output_dir'] = '%s/runs/%s' % (FT, name)
            cfg['job_name'] = name
            if short == 'smolvla':
                cfg['policy']['input_features']['observation.state']['shape'] = [state_dim]
                if not is_smoke:
                    cfg['steps'], cfg['eval_steps'], cfg['save_freq'] = steps, every, every
            json.dump(cfg, open(D + name + '.json', 'w'), indent=2)
            print('wrote', name, cfg['steps'], cfg['batch_size'])
