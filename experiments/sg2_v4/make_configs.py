"""Write the train config for sg2_bin_v4 (old 39 + new 59 episodes) with a fixed validation set of 16 episodes.

Dataset episode index = position in the manifest: the old episodes first (v3 order without 12-14/ep_0019), then the 12-17 episodes in id order without ep_0006.
"""
import copy
import json

FT = __import__('os').path.expandvars('$FT_ROOT')
BASE = FT + '/runs/pi05_sg2_bin_v3/checkpoints/010000/pretrained_model/train_config.json'
DATA = FT + '/data_v4/lerobot/sg2_bin_v4'
N = 98

# validation of the earlier runs (v3 indices 3, 5, 12, 13, 21, 31, 33, 36); 12-14/ep_0019 (v3 index 7) is gone, so later indices move down by one
VAL_OLD = [3, 5, 11, 12, 20, 30, 32, 35]
# 12-17 episodes 5, 13, 20, 28, 36, 44, 52, 59: index = 39 + position in the id order without ep_0006
VAL_NEW = [39 + (n - 1 if n < 6 else n - 2) for n in (5, 13, 20, 28, 36, 44, 52, 59)]
VAL = VAL_OLD + VAL_NEW
TRAIN = [i for i in range(N) if i not in VAL]


def config(name, augment, **changes):
    cfg = json.load(open(BASE))
    cfg['dataset'].update(repo_id='local/sg2_bin_v4', root=DATA, episodes=TRAIN + VAL, eval_split=len(VAL) / N)   # LeRobot holds out the LAST share of the list
    cfg['dataset']['image_transforms']['enable'] = augment
    cfg['dataset']['image_transforms']['tfs']['affine']['weight'] = 0.0      # no rotate/shift: the bottle must stay where the joints expect it
    cfg.update(output_dir='%s/runs/%s' % (FT, name), job_name=name, eval_steps=1000, save_freq=1000, steps=8000, max_eval_samples=0)
    cfg.update(copy.deepcopy(changes))
    path = '%s/sg2_v4/%s.json' % (FT, name)
    json.dump(cfg, open(path, 'w'), indent=2)
    print('wrote', path, '| train', len(TRAIN), 'val', len(VAL), '| val old', VAL_OLD, 'val new', VAL_NEW)


config('smoke_sg2_v4', True, steps=40, eval_steps=20, log_freq=5, save_checkpoint=False)
config('smoke_sg2_v4_b16', True, steps=10, eval_steps=0, log_freq=1, save_checkpoint=False, batch_size=16)
config('pi05_sg2_bin_v4_aug', True)
# batch 16: half the steps, and eval / save every 500 steps = the same number of samples between checkpoints as 1000 steps at batch 8
config('pi05_sg2_bin_v4_aug_b16', True, batch_size=16, steps=4000, eval_steps=500, save_freq=500)
