"""Print which episodes each old-data run trained on."""
import json

FT = __import__('os').path.expandvars('$FT_ROOT')
for run in ['sd_smolvla', 'act_sg2_bin_v5', 'all_sd_smolvla_s1']:
    c = json.load(open(f'{FT}/runs/{run}/checkpoints/last/pretrained_model/train_config.json'))['dataset']
    eps = c.get('episodes')
    print(run, c['root'], None if eps is None else (len(eps), eps))
