"""ACT configs on the three dataset variants (same recipe as act_sg2_bin_v5). Run: python make_variant_configs.py"""
import json

FT = __import__('os').path.expandvars('$FT_ROOT')
base = json.load(open(FT + '/sg2_v6/act_sg2_bin_v5.json'))
smoke_base = json.load(open(FT + '/sg2_v6/smoke_act.json'))

for variant in ('coords', 'mask', 'both'):
    for template, name in ((smoke_base, 'smoke_act_' + variant), (base, 'act_' + variant)):
        cfg = json.loads(json.dumps(template))
        cfg['dataset']['repo_id'] = 'local/sg2_bin_v5_green_' + variant
        cfg['dataset']['root'] = '%s/data_v5/lerobot/sg2_bin_v5_green_%s' % (FT, variant)
        cfg['output_dir'] = '%s/runs/%s' % (FT, name)
        cfg['job_name'] = name
        path = '%s/sg2_v6/%s.json' % (FT, name)
        json.dump(cfg, open(path, 'w'), indent=2)
        print('wrote', path)
