"""train_fp32rel.py (FP32=1 REL=1) with lora.py's rank-16 adapters on the vision tower.

usage: FP32=1 REL=1 STATE_DROP_P=0.5 SAVE_STEPS=8000 python train_lora_rel.py --config_path=...
"""
import os
import runpy
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

if __name__ == '__main__':
    import lora

    lora.install()
    runpy.run_path(os.path.join(HERE, 'train_fp32rel.py'), run_name='__main__')
