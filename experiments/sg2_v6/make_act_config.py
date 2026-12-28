"""ACT from scratch on the v5 data (same episodes, split and augmentation), for comparison with pi0.5. Run: python make_act_config.py"""
import json

FT = __import__('os').path.expandvars('$FT_ROOT')
cfg = json.load(open(FT + '/sg2_v5/pi05_sg2_bin_v5_green.json'))
cfg['policy'] = dict(type='act', device='cuda', push_to_hub=False, chunk_size=50, n_action_steps=50)
cfg['peft'] = None
# ACT defaults: a small model trained with a larger batch and a constant learning rate of 1e-5 for many steps
for name, steps, batch, smoke in (('smoke_act', 10, 8, True), ('act_sg2_bin_v5', 20000, 8, False)):
    c = dict(cfg, output_dir='%s/runs/%s' % (FT, name), job_name=name, steps=steps, batch_size=batch,
             eval_steps=0 if smoke else 1000, save_freq=2000, log_freq=1 if smoke else 100)
    if smoke:
        c['save_checkpoint'] = False
    path = '%s/sg2_v6/%s.json' % (FT, name)
    json.dump(c, open(path, 'w'), indent=2)
    print('wrote', path)
