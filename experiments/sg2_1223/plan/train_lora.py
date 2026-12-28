"""../train_save_at.py (state hiding, chosen save steps) with lora.py on the vision tower; everything else as smolvla_1223.

usage: python train_lora.py --config_path=...
"""
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import train_save_at  # noqa: E402  (installs state hiding and the save steps, also in spawned workers)

import lora  # noqa: E402

lora.install()


def report(policy):
    """Which parameters will train, grouped by part of the model."""
    groups = {}
    for name, p in policy.named_parameters():
        if p.requires_grad:
            part = 'vision_lora' if name.startswith('vision_lora') else 'vision_base' if '.vision_model.' in name else \
                'vlm_base' if '.vlm.' in name else 'expert_and_projections'
            groups[part] = groups.get(part, 0) + p.numel()
    print('[lora] trainable parameters: %s' % groups, flush=True)


if __name__ == '__main__':
    lerobot_train = train_save_at.lerobot_train
    inner_optimizer = lerobot_train.make_optimizer_and_scheduler

    def make_and_report(cfg, policy):
        report(policy)
        return inner_optimizer(cfg, policy)

    lerobot_train.make_optimizer_and_scheduler = make_and_report
    lerobot_train.main()
