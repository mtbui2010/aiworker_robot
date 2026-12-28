"""Training configs: SmolVLA copied from sg2_all/all_sd_smolvla_s*.json, ACT copied from sg2_v6/act_sg2_bin_v5.json; only the
dataset, output folder, job name and seed change (ACT also: all episodes of the train set, no eval split).

usage: make_configs.py [SMOKE_RUNS_DIR]     with a folder, also writes 20-step smoke configs that save there
"""
import json
import sys

FT = __import__('os').path.expandvars('$FT_ROOT')
HERE = FT + '/sg2_1223'
DATA = FT + '/data_1223/lerobot/sg2_1223_train'


def config(template, name, seed, runs):
    cfg = json.load(open(template))
    cfg['dataset'].update(repo_id='local/sg2_1223_train', root=DATA, episodes=None, eval_split=0.0)
    cfg.update(output_dir='%s/%s' % (runs, name), job_name=name, seed=seed, eval_steps=0)
    return cfg


def write(name, cfg):
    with open('%s/%s.json' % (HERE, name), 'w') as fh:
        json.dump(cfg, fh, indent=2)
    print('wrote', name, '| steps', cfg['steps'], 'batch', cfg['batch_size'], 'seed', cfg['seed'])


def main(smoke_runs=None):
    templates = {'smolvla_1223': FT + '/sg2_all/all_sd_smolvla_s%d.json', 'act_1223': FT + '/sg2_v6/act_sg2_bin_v5.json',
                 'pi05_1223': FT + '/sg2_v6/sd_pi05lora.json'}
    # sd_pi05lora was configured for 5000 steps, hit its 5 h cap at step 3388 and was scored at 2000 and 3000: train 3000 here
    # (its learning-rate schedule does not depend on the step count)
    steps = {'pi05_1223': 3000}
    for model, template in templates.items():
        for k in (1, 2):
            path = template % k if '%d' in template else template
            cfg = config(path, '%s_s%d' % (model, k), 1000 + k, HERE + '/runs')
            cfg['steps'] = steps.get(model, cfg['steps'])
            write('%s_s%d' % (model, k), cfg)
        if smoke_runs:
            path = template % 1 if '%d' in template else template
            cfg = config(path, 'smoke_' + model, 1000, smoke_runs)
            cfg.update(steps=20, save_freq=20, log_freq=1)
            write('smoke_' + model + ('_1223' if not model.endswith('1223') else ''), cfg)


if __name__ == '__main__':
    main(*sys.argv[1:2])
