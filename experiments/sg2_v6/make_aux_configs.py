"""Configs for the auxiliary-task SmolVLA runs (aux_smolvla_s1..3, 3000 steps, seeds 1001-1003) and the learning-curve runs
(lc25_s1, lc25_s2, lc50_s1, lc75_s1: a share of the 51 training episodes spread evenly over the bottle x position).
Each also gets a smoke config. The subsets are written to lc_<share>.json (the episode list), used through the dataset `episodes` field.
Run: python make_aux_configs.py"""
import json

D = __import__('os').path.expandvars('$FT_ROOT/sg2_v6/')
FT = __import__('os').path.expandvars('$FT_ROOT')
VAL = [3, 10, 17, 25, 32, 39, 46, 54]


def write(template, name, seed, episodes=None):
    cfg = json.load(open(D + template + '.json'))
    cfg['seed'] = seed
    cfg['output_dir'] = '%s/runs/%s' % (FT, name)
    cfg['job_name'] = name
    if episodes is not None:
        cfg['dataset']['episodes'] = episodes
    json.dump(cfg, open(D + name + '.json', 'w'), indent=2)


def spread_subset(share):
    """Training episodes sorted by the bottle x position, then every k-th one, so all positions stay covered."""
    rows = json.load(open(FT + '/analysis/out/bottle_map.json'))['rows']
    train = sorted((r for r in rows if r['ep'] not in VAL), key=lambda r: r['blob'][0])
    count = round(len(train) * share)
    picks = sorted({int(i * len(train) / count) for i in range(count)})
    return sorted(train[i]['ep'] for i in picks)


for seed in (1, 2, 3):
    for template, name in (('smoke_sd_smolvla', 'smoke_aux_smolvla_s%d' % seed), ('sd_smolvla', 'aux_smolvla_s%d' % seed)):
        write(template, name, 1000 + seed)
for share, seeds in ((25, (1, 2)), (50, (1,)), (75, (1,))):
    episodes = spread_subset(share / 100)
    json.dump(episodes, open(D + 'lc%d_episodes.json' % share, 'w'))
    for seed in seeds:
        for template, name in (('smoke_sd_smolvla', 'smoke_lc%d_s%d' % (share, seed)), ('sd_smolvla', 'lc%d_s%d' % (share, seed))):
            write(template, name, 1000 + seed, episodes)
    print('lc%d: %d episodes' % (share, len(episodes)), episodes[:6], '...')
print('done')
