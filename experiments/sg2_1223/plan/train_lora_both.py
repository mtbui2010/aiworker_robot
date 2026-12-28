"""train_lora.py with rank LORA_RANK on the vision tower and on the action expert (expert base frozen), see lora_expert.py.

usage: LORA_RANK=64 python train_lora_both.py --config_path=...
"""
import os
import runpy
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

import train_save_at  # noqa: E402  (state hiding and save steps, also in spawned workers)

import lora  # noqa: E402

lora.RANK = int(os.environ['LORA_RANK'])

if __name__ == '__main__':
    import lora_expert

    lerobot_train = train_save_at.lerobot_train
    inner_optimizer = lerobot_train.make_optimizer_and_scheduler

    def report_and_make(cfg, policy):
        lora_expert.report(policy)
        return inner_optimizer(cfg, policy)

    lerobot_train.make_optimizer_and_scheduler = report_and_make
    lora_expert.install()  # train_lora.py's own lora.install() is skipped below, so the vision adapters attach once
    lora.install = lambda: None
    runpy.run_path(os.path.join(HERE, 'train_lora.py'), run_name='__main__')
