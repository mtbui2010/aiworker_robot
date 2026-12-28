"""Batch-8 variants of the pi0.5 LoRA-all + full expert configs (batch 16 peaked at 23.1 GB of 23.4 GB): twice the steps keeps the samples seen."""
import json

FT = __import__('os').path.expandvars('$FT_ROOT/sg2_v6')
for name, steps in (('smoke_pi05_lora_all', None), ('pi05_lora_all', 6000)):
    cfg = json.load(open('%s/%s.json' % (FT, name)))
    cfg['batch_size'] = 8
    cfg['output_dir'] = cfg['output_dir'] + '_b8'
    cfg['job_name'] = cfg['job_name'] + '_b8'
    if steps:
        cfg['steps'] = steps
        cfg['eval_steps'] = 1000
        cfg['save_freq'] = 1000
    json.dump(cfg, open('%s/%s_b8.json' % (FT, name), 'w'), indent=2)
    print('wrote', name + '_b8')
