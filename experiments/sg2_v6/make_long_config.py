"""SmolVLA with hidden state (probability 0.5) for a LONG run: 8000 steps, evaluation and checkpoint every 500, to see the whole curve.
Run: python make_long_config.py"""
import json

D = __import__('os').path.expandvars('$FT_ROOT/sg2_v6/')
cfg = json.load(open(D + 'sd_smolvla.json'))
cfg['steps'], cfg['eval_steps'], cfg['save_freq'] = 8000, 500, 500
cfg['output_dir'] = __import__('os').path.expandvars('$FT_ROOT/runs/sd_smolvla_long')
cfg['job_name'] = 'sd_smolvla_long'
json.dump(cfg, open(D + 'sd_smolvla_long.json', 'w'), indent=2)
smoke = json.load(open(D + 'smoke_sd_smolvla.json'))
smoke['output_dir'] = __import__('os').path.expandvars('$FT_ROOT/runs/smoke_sd_smolvla_long')
smoke['job_name'] = 'smoke_sd_smolvla_long'
json.dump(smoke, open(D + 'smoke_sd_smolvla_long.json', 'w'), indent=2)
print('wrote sd_smolvla_long 8000 steps')
