"""train_lora.py with the adapter rank taken from the environment (lora.py keeps its own default for other users).

usage: LORA_RANK=64 python train_lora_rank.py --config_path=...
A checkpoint with a rank other than lora.py's default has to be loaded with that rank, see eval_lora_rank.py.
"""
import os
import runpy
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

import train_save_at  # noqa: E402,F401  (state hiding and save steps, also in spawned workers)

import lora  # noqa: E402

lora.RANK = int(os.environ['LORA_RANK'])

if __name__ == '__main__':
    runpy.run_path(os.path.join(HERE, 'train_lora.py'), run_name='__main__')
