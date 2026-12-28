"""Train configs for sg2_bin_v5_green: the 59 good 12-18 episodes only, prompt "bin the green bottle", 8 validation episodes.

Dataset episode index = position in the manifest (id order ep_0003 .. ep_0061, so index = ep number - 3).
"""
import copy
import json
import os

FT = __import__('os').path.expandvars('$FT_ROOT')
BASE = FT + '/runs/pi05_sg2_bin_v3/checkpoints/010000/pretrained_model/train_config.json'
DATA = FT + '/data_v5/lerobot/sg2_bin_v5_green'
N = 59

VAL = [3, 10, 17, 25, 32, 39, 46, 54]            # episodes ep_0006, 13, 20, 28, 35, 42, 49, 57: spread over the whole day
TRAIN = [i for i in range(N) if i not in VAL]


def config(name, **changes):
    cfg = json.load(open(BASE))
    cfg['dataset'].update(repo_id='local/sg2_bin_v5_green', root=DATA, episodes=TRAIN + VAL, eval_split=len(VAL) / N)   # LeRobot holds out the LAST share
    cfg['dataset']['image_transforms']['enable'] = True
    cfg['dataset']['image_transforms']['tfs']['affine']['weight'] = 0.0      # no rotate/shift: the bottle must stay where the joints expect it
    cfg.update(output_dir='%s/runs/%s' % (FT, name), job_name=name, eval_steps=500, save_freq=500, steps=5000, max_eval_samples=0, batch_size=16)
    cfg.update(copy.deepcopy(changes))
    path = '%s/sg2_v5/%s.json' % (FT, name)
    json.dump(cfg, open(path, 'w'), indent=2)
    print('wrote', path, '| train', len(TRAIN), 'val', len(VAL))


os.makedirs(FT + '/sg2_v5', exist_ok=True)
config('smoke_sg2_v5', steps=10, eval_steps=0, log_freq=1, save_checkpoint=False)
config('pi05_sg2_bin_v5_green')
