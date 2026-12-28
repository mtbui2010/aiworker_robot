"""Write the smoke, augmented and no-augmentation train configs from the sg2_bin_v3 run's config."""
import copy
import json

FT = __import__('os').path.expandvars('$FT_ROOT')
BASE = FT + '/runs/pi05_sg2_bin_v3/checkpoints/010000/pretrained_model/train_config.json'
# held out: both grasp styles of both grippers and both recording days (episodes 3 and 5 are day 14)
VAL = [3, 5, 12, 13, 21, 31, 33, 36]
TRAIN = [i for i in range(40) if i not in VAL]


def config(name, augment, **changes):
    cfg = json.load(open(BASE))
    # LeRobot holds out the LAST eval_split share of this list, so the validation episodes go at the end
    cfg['dataset'].update(episodes=TRAIN + VAL, eval_split=len(VAL) / 40)
    cfg['dataset']['image_transforms']['enable'] = augment
    cfg['dataset']['image_transforms']['tfs']['affine']['weight'] = 0.0  # no rotate/shift: the bottle must stay where the joints expect it
    cfg.update(output_dir='%s/runs/%s' % (FT, name), job_name=name, eval_steps=1000, save_freq=1000, steps=10000, max_eval_samples=0)
    cfg.update(copy.deepcopy(changes))
    path = '%s/sg2_aug/%s.json' % (FT, name)
    json.dump(cfg, open(path, 'w'), indent=2)
    print('wrote', path)


config('smoke_sg2_aug', True, steps=40, eval_steps=20, log_freq=5, save_checkpoint=False)
config('pi05_sg2_bin_v3_aug', True)
config('pi05_sg2_bin_v3_noaug', False)
