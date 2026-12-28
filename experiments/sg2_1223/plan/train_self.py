"""fp32 expert SmolVLA on phase-mixed actions with self-reported flags (phase_self.py): else as ../train_save_at.py.

usage: PHASE_FILE=plan/phase_data/NAME.json STATE_DROP_P=0.5 SAVE_STEPS=8000 python train_self.py --config_path=...
Final weights only. The dataset hands out normalised actions of 18 dimensions, so the normalizer gets mean 0 / std 1.
"""
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

if __name__ == '__main__':
    os.environ['PHASE_HIDE_P'] = os.environ['STATE_DROP_P']
os.environ['STATE_DROP_P'] = '0'          # before train_statedrop reads it: phase_self.py hides the state afterwards

import train_save_at  # noqa: E402  (save steps, also in spawned workers)
import train_statedrop  # noqa: E402

import phase_self  # noqa: E402

phase_self.install_dataset(os.environ['PHASE_FILE'], float(os.environ['PHASE_HIDE_P']))    # also in spawned workers

if __name__ == '__main__':
    if os.environ.get('LORA') == '1':       # rank-16 adapters on the vision tower (lora.py)
        import lora

        lora.install()
    from lerobot.common import train_utils

    import fp32rel

    assert train_statedrop.P == 0, 'the dataset wrapper still hides the state'
    train_utils.save_training_state = lambda *args, **kwargs: None      # final weights only
    lerobot_train = train_save_at.lerobot_train
    fp32rel.install_fp32()
    inner_policy = lerobot_train.make_policy
    inner_processors = lerobot_train.make_pre_post_processors
    widened = {}

    def wide_policy(*args, **kwargs):
        meta = kwargs['ds_meta']
        phase_self.widen(meta)
        widened['stats'] = meta.stats
        policy = inner_policy(*args, **kwargs)
        shape = tuple(policy.config.output_features['action'].shape)
        assert shape == (phase_self.ACTION_DIM,), 'policy action shape %s' % (shape,)
        print('[self] action dimensions %d (flags %s); state hidden %s'
              % (shape[0], ', '.join(phase_self.FLAGS), os.environ['PHASE_HIDE_P']), flush=True)
        return policy

    def identity_actions(*args, **kwargs):
        stats = dict(kwargs['preprocessor_overrides']['normalizer_processor']['stats'])
        stats['action'] = widened['stats']['action']
        kwargs['preprocessor_overrides']['normalizer_processor']['stats'] = stats
        kwargs['postprocessor_overrides']['unnormalizer_processor']['stats'] = stats
        return inner_processors(*args, **kwargs)

    lerobot_train.make_policy = wide_policy
    lerobot_train.make_pre_post_processors = identity_actions
    lerobot_train.main()
