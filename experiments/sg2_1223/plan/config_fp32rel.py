"""Run config of the fp32 / relative chain: the real-only config of seed 1001 with another seed, set and length.

usage: config_fp32rel.py NAME SEED all|strip [STEPS] [cpu]     writes plan/configs/NAME.json
strip = train without the episodes of plan/strip_episodes.json; cpu = tiny batch on the CPU, for a quick check.
"""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SG = HERE.parent

name, seed, subset = sys.argv[1:4]
steps = int(sys.argv[4]) if len(sys.argv) > 4 else 8000
config = json.loads((SG / 'smolvla_1223_s1.json').read_text())
config.update(output_dir=str(HERE / 'runs' / name), job_name=name, seed=int(seed), steps=steps)
assert subset in ('all', 'strip'), subset
if os.environ.get('TRAIN_ROOT'):                 # another training set than the 78 demos
    root = Path(os.environ['TRAIN_ROOT'])
    config['dataset'].update(root=str(root), repo_id='local/' + root.name)
if subset == 'strip':
    config['dataset']['episodes'] = json.loads((HERE / 'strip_episodes.json').read_text())['kept_train_episodes']
if 'cpu' in sys.argv[5:]:
    config.update(batch_size=2, num_workers=0, log_freq=1)
    config['policy']['device'] = 'cpu'
(HERE / 'configs' / (name + '.json')).write_text(json.dumps(config, indent=2))
