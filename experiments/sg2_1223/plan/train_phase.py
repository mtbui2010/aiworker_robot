"""fp32 expert SmolVLA on phase-mixed actions (phase.py): else as ../train_save_at.py; final weights only.

usage: PHASE_FILE=plan/phase_data/NAME.json STATE_DROP_P=0.5 SAVE_STEPS=8000 python train_phase.py --config_path=...
The dataset hands out normalised mixed actions, so the normalizer gets mean 0 / std 1 for them.
"""
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

if __name__ == '__main__':
    os.environ['PHASE_HIDE_P'] = os.environ['STATE_DROP_P']
os.environ['STATE_DROP_P'] = '0'          # before train_statedrop reads it: phase.py hides the state after the conversion

import train_save_at  # noqa: E402  (save steps, also in spawned workers)
import train_statedrop  # noqa: E402

import phase  # noqa: E402

phase.install_dataset(os.environ['PHASE_FILE'], float(os.environ['PHASE_HIDE_P']))    # also in spawned workers

if __name__ == '__main__':
    import numpy as np
    from lerobot.common import train_utils

    import fp32rel

    assert train_statedrop.P == 0, 'the dataset wrapper still hides the state'
    train_utils.save_training_state = lambda *args, **kwargs: None      # final weights only
    lerobot_train = train_save_at.lerobot_train
    fp32rel.install_fp32()
    inner_processors = lerobot_train.make_pre_post_processors

    def identity_actions(*args, **kwargs):
        stats = dict(kwargs['preprocessor_overrides']['normalizer_processor']['stats'])
        stats['action'] = {**stats['action'], 'mean': np.zeros(16), 'std': np.ones(16)}
        kwargs['preprocessor_overrides']['normalizer_processor']['stats'] = stats
        kwargs['postprocessor_overrides']['unnormalizer_processor']['stats'] = stats
        print('[phase] actions come normalised from the dataset; state hidden %s after the conversion'
              % os.environ['PHASE_HIDE_P'], flush=True)
        return inner_processors(*args, **kwargs)

    lerobot_train.make_pre_post_processors = identity_actions
    lerobot_train.main()
