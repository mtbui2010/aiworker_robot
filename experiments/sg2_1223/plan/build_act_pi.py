"""Run configs of chain_act_pi.sh.

usage: build_act_pi.py act|pi05 NAME SEED SET_ROOT     writes plan/configs/NAME.json
  act  = ../act_1223_s1.json (20000 steps, batch 8) with another seed and set
  pi05 = sg2_v5/pi05_sg2_bin_v5_green.json (expert only from pi05_base, augmentation, batch 16, 5000 steps) on our set, without
         the validation split
"""
import json
import sys
from pathlib import Path

FT = Path(__import__('os').path.expandvars('$FT_ROOT'))
PLAN = FT / 'sg2_1223/plan'
TEMPLATES = {'act': FT / 'sg2_1223/act_1223_s1.json', 'pi05': FT / 'sg2_v5/pi05_sg2_bin_v5_green.json'}


def main(model, name, seed, root):
    cfg = json.loads(TEMPLATES[model].read_text())
    cfg['dataset'].update(repo_id='local/' + Path(root).name, root=str(root), episodes=None, eval_split=0.0)
    cfg.update(output_dir=str(PLAN / 'runs' / name), job_name=name, seed=int(seed), eval_steps=0, resume=False)
    cfg['save_freq'] = cfg['steps']
    (PLAN / 'configs' / (name + '.json')).write_text(json.dumps(cfg, indent=2))


if __name__ == '__main__':
    main(*sys.argv[1:5])
