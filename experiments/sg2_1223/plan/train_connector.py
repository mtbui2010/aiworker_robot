"""../train_save_at.py (state hiding, chosen save steps) with a trainable connector (connector.py); else as smolvla_1223.

usage: python train_connector.py --config_path=...
"""
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

import train_save_at  # noqa: E402  (state hiding and save steps, also in spawned workers)

import connector  # noqa: E402

if __name__ == '__main__':
    connector.install()
    lerobot_train = train_save_at.lerobot_train
    inner_optimizer = lerobot_train.make_optimizer_and_scheduler

    def report_and_make(cfg, policy):
        counts = {}
        for name, p in policy.named_parameters():
            if p.requires_grad:
                part = 'connector' if name.startswith(connector.PREFIX) else \
                    'vlm_other' if '.vlm.' in name else 'expert_and_projections'
                counts[part] = counts.get(part, 0) + p.numel()
        print('[connector] trainable parameters: %s total %d' % (counts, sum(counts.values())), flush=True)
        assert counts.get('connector') and 'vlm_other' not in counts, 'wrong set of trainable parameters'
        return inner_optimizer(cfg, policy)

    lerobot_train.make_optimizer_and_scheduler = report_and_make
    lerobot_train.main()
