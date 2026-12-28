"""CPU checks of fp32rel.py.

usage: check_fp32rel.py data              before training: absolute -> relative -> absolute gives the recorded actions, and a
                                          sample with the state hidden has the same target as one with it shown
       check_fp32rel.py served CHECKPOINT vlaserve's own lerobot backend on the CPU, no server: dtype of the loaded expert and
                                          whether the returned joints are absolute
"""
import json
import os
import sys
from pathlib import Path

os.environ['CUDA_VISIBLE_DEVICES'] = ''
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import numpy as np  # noqa: E402
import torch  # noqa: E402

import fp32rel  # noqa: E402

torch.set_num_threads(8)
ROOT = fp32rel.FT / 'data_1223/lerobot/sg2_1223_train'
BASE = fp32rel.FT / 'sg2_1223/runs/smolvla_1223_s1/checkpoints/008000/pretrained_model'
VLASERVE = __import__('os').path.expandvars('$WORK_ROOT/vlaserve')


def check_data():
    from lerobot.configs.policies import PreTrainedConfig
    from lerobot.datasets.lerobot_dataset import LeRobotDataset
    from lerobot.policies.factory import make_pre_post_processors
    from lerobot.processor import NormalizerProcessorStep, UnnormalizerProcessorStep

    data = LeRobotDataset('local/check', root=ROOT, video_backend='pyav',
                          delta_timestamps={'action': [i / 15 for i in range(50)], 'observation.state': [0.0]})
    names = data.meta.features['action']['names']
    stats = dict(data.meta.stats)
    stats['action'] = {**stats['action'], **fp32rel.relative_stats(ROOT, None, names)}
    config = PreTrainedConfig.from_pretrained(str(BASE))
    config.device = 'cpu'

    def processors():
        features = {**config.input_features, **config.output_features}
        pre, post = make_pre_post_processors(
            config, pretrained_path='lerobot/smolvla_base',
            preprocessor_overrides={'device_processor': {'device': 'cpu'}, 'rename_observations_processor': {'rename_map': {}},
                                    'normalizer_processor': {'stats': stats, 'features': features,
                                                             'norm_map': config.normalization_mapping}},
            postprocessor_overrides={'unnormalizer_processor': {'stats': stats, 'features': config.output_features,
                                                                'norm_map': config.normalization_mapping}})
        fp32rel.add_steps(pre, post, names)
        assert any(isinstance(s, NormalizerProcessorStep) for s in pre.steps)
        assert any(isinstance(s, UnnormalizerProcessorStep) for s in post.steps)
        return pre, post

    picks = [0, 400, 2000, 9000, len(data) - 30]
    items = [data[i] for i in picks]
    batch = {k: torch.stack([s[k] for s in items]) for k in items[0] if k.startswith('observation.') or k == 'action'}
    batch['task'] = ['bin the green bottle'] * len(picks)
    recorded, state = batch['action'].clone(), batch['observation.state'].clone()
    mean = stats['observation.state']['mean']
    out = {}
    pre, post = processors()
    for probability in (0.0, 1.0):                 # the patch replaces the class method: later values wrap earlier ones
        fp32rel.hide_after_relative(probability, mean)
        done = pre({k: (v.clone() if torch.is_tensor(v) else v) for k, v in batch.items()})
        out[probability] = (done['action'].clone(), done['observation.state'].clone())
        if probability == 0.0:
            back = post(done['action'])
            error = float((back - recorded).abs().max())
            raw = done['action'] * torch.as_tensor(stats['action']['std'] + 0, dtype=torch.float32) + \
                torch.as_tensor(stats['action']['mean'] + 0, dtype=torch.float32)
            arm = [i for i in range(16) if i not in fp32rel.GRIPPERS]
            expected = recorded - state
            assert torch.allclose(raw[..., arm], expected[..., arm], atol=1e-4), 'arm targets are not action - state'
            assert torch.allclose(raw[..., list(fp32rel.GRIPPERS)], recorded[..., list(fp32rel.GRIPPERS)], atol=1e-4), \
                'grippers are not absolute'
            assert error < 1e-4, 'absolute -> relative -> absolute differs by %g' % error
            print('round trip: max error %.1e rad; arms relative, grippers absolute' % error)
    assert torch.equal(out[0.0][0], out[1.0][0]), 'hiding the state changed the target'
    assert not torch.equal(out[0.0][1], out[1.0][1]), 'the state was not hidden'
    print('hidden vs shown state: identical targets, different model state (%.3f max difference)'
          % float((out[0.0][1] - out[1.0][1]).abs().max()))


def check_served(checkpoint):
    sys.path.insert(0, VLASERVE)
    from vlaserve.backends.base import Observation
    from vlaserve.backends.lerobot_backend import LeRobotBackend

    import common as K

    backend = LeRobotBackend(Path(checkpoint), device='cpu')
    expert = backend.policy.model.vlm_with_expert.lm_expert
    dtypes = sorted({str(p.dtype) for p in expert.parameters()})
    sample = K.Frames('held')(0, 0)
    images = {c: (sample['observation.images.' + c] * 255).round().byte().permute(1, 2, 0).numpy() for c in K.CAMS}
    state = sample['observation.state'].numpy()
    chunk = backend.predict(Observation(images=images, state=state, task='bin the green bottle'), seed=1234).actions
    print('served by vlaserve: expert dtype %s -> fp32 %s' % (dtypes, 'kept' if dtypes == ['torch.float32'] else 'NOT kept'))
    steps = [s['registry_name'] for s in json.loads((Path(checkpoint) / 'policy_postprocessor.json').read_text())['steps']]
    print('served chunk %s: |first step - state| max %.3f rad, |first step| max %.3f rad, absolute step saved: %s' % (
        chunk.shape, float(np.abs(chunk[0] - state)[:7].max()), float(np.abs(chunk[0][:7]).max()),
        'absolute_actions_processor' in steps))


if __name__ == '__main__':
    if sys.argv[1] == 'data':
        check_data()
    else:
        sys.path.insert(0, str(HERE.parents[1] / 'sg2_1223/dissect'))
        check_served(sys.argv[2])
