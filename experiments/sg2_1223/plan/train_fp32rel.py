"""../train_save_at.py with the options of fp32rel.py, saving the final weights only (no optimizer state).

usage: FP32=0|1 REL=0|1 STATE_DROP_P=0.5 SAVE_STEPS=8000 python train_fp32rel.py --config_path=...
With REL=1 the dataset-level state hiding is switched off and the same probability is applied after the relative step.
"""
import json
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

FP32, REL = os.environ.get('FP32') == '1', os.environ.get('REL') == '1'
if REL and __name__ == '__main__':
    os.environ['HIDE_AFTER_REL_P'] = os.environ['STATE_DROP_P']
if REL:
    os.environ['STATE_DROP_P'] = '0'                    # before train_statedrop reads it, also in spawned workers

import train_save_at  # noqa: E402  (state hiding and save steps, also in spawned workers)
import train_statedrop  # noqa: E402

import fp32rel  # noqa: E402

if __name__ == '__main__':
    if os.environ.get('LORA') == '1':       # rank-16 adapters on the vision tower (lora.py)
        import lora

        lora.install()
    from lerobot.common import train_utils

    train_utils.save_training_state = lambda *args, **kwargs: None      # final weights only
    lerobot_train = train_save_at.lerobot_train
    config_path = next(a.split('=', 1)[1] for a in sys.argv if a.startswith('--config_path='))
    data = json.loads(open(config_path).read())['dataset']
    if FP32:
        fp32rel.install_fp32()
    if REL:
        assert train_statedrop.P == 0, 'the dataset still hides the state'
        probability = float(os.environ['HIDE_AFTER_REL_P'])
        names = json.loads(open(os.path.join(data['root'], 'meta/info.json')).read())['features']['action']['names']
        stats = fp32rel.relative_stats(data['root'], data.get('episodes'), names)
        inner_processors = lerobot_train.make_pre_post_processors

        def relative_processors(*args, **kwargs):
            before = kwargs['preprocessor_overrides']['normalizer_processor']['stats']
            after = dict(before)
            after['action'] = {**before['action'], **stats}
            kwargs['preprocessor_overrides']['normalizer_processor']['stats'] = after
            kwargs['postprocessor_overrides']['unnormalizer_processor']['stats'] = after
            pre, post = inner_processors(*args, **kwargs)
            fp32rel.add_steps(pre, post, names)
            fp32rel.hide_after_relative(probability, before['observation.state']['mean'])
            print('[rel] relative joints, absolute grippers; state hidden %.2f after the conversion; action std %s'
                  % (probability, [round(float(v), 3) for v in stats['std']]), flush=True)
            return pre, post

        lerobot_train.make_pre_post_processors = relative_processors

    inner_optimizer = lerobot_train.make_optimizer_and_scheduler

    def report_and_make(cfg, policy):
        counts = {}
        for name, p in policy.named_parameters():
            if p.requires_grad:
                assert '.vlm.' not in name, 'the VLM must stay frozen'
                counts[str(p.dtype)] = counts.get(str(p.dtype), 0) + p.numel()
        print('[fp32rel] FP32=%d REL=%d trainable by dtype: %s' % (FP32, REL, counts), flush=True)
        assert not FP32 or list(counts) == ['torch.float32'], 'a trainable weight is not float32'
        return inner_optimizer(cfg, policy)

    lerobot_train.make_optimizer_and_scheduler = report_and_make
    lerobot_train.main()
