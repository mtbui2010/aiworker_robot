"""Checks of phase_self.py.

usage: check_self.py data plan/phase_data/NAME.json    CPU, before training: round trip with flags in every phase, the decoder
                                                       picks the announced statistics, hidden state keeps the targets
       check_self.py overfit CHECKPOINT_DIR            after a short run on two episodes: do the predicted flags follow the
                                                       phases on those episodes, and is decoding by them right (cm)
"""
import json
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
if sys.argv[1] == 'data':
    os.environ['CUDA_VISIBLE_DEVICES'] = ''

import numpy as np  # noqa: E402
import torch  # noqa: E402

import phase  # noqa: E402
import phase_self  # noqa: E402

TIMES = {'action': [i / 15 for i in range(phase.CHUNK)], 'observation.state': [0.0]}


def check_data(path):
    from lerobot.datasets.lerobot_dataset import LeRobotDataset
    from lerobot.transforms import ImageTransforms, ImageTransformsConfig

    record = json.loads(Path(path).read_text())
    data = LeRobotDataset('local/check', root=phase.TRAIN, delta_timestamps=TIMES, video_backend='pyav',
                          image_transforms=ImageTransforms(ImageTransformsConfig()))
    episode = record['episodes'][0]
    start = int(np.nonzero(np.array(data.hf_dataset['episode_index']) == episode)[0][0])
    table = record['phases'][str(episode)]
    picks = {name: start + table.index(p) + 5 for p, name in enumerate(phase.NAMES)}
    recorded = {name: data[i] for name, i in picks.items()}
    phase_self.widen(data.meta)
    assert data.meta.features['action']['shape'] == [18] and len(data.meta.stats['action']['mean']) == 18
    phase_self.install_dataset(path, 0.0)
    shown = {name: data[i] for name, i in picks.items()}
    phase_self.HIDE = 1.0
    hidden = {name: data[i] for name, i in picks.items()}
    rng = np.random.default_rng(0)
    for p, name in enumerate(phase.NAMES):
        rep = phase.REP_OF[p]
        state = recorded[name]['observation.state'].reshape(-1).numpy()
        true = recorded[name]['action'].numpy()
        output = shown[name]['action'].numpy().astype(np.float64)
        assert output.shape == (phase.CHUNK, 18) and np.allclose(output[:, 16:], phase_self.flags(rep)), 'flags of ' + name
        noisy = output + np.c_[np.zeros((phase.CHUNK, 16)), rng.normal(0, 0.3, (phase.CHUNK, 2))]   # noise on the flags
        joints, said = phase_self.decode(noisy, state, record)
        error = float(np.abs(joints - true).max())
        assert said == rep and error < 1e-4, 'round trip %s: said %d, error %g' % (name, said, error)
        others = [float(np.abs(phase.to_joints(output[:, :16], r, state, record) - true).max()) for r in range(3) if r != rep]
        assert min(others) > 1e-2, 'another representation decodes as well: ' + name
        assert torch.allclose(hidden[name]['action'], shown[name]['action']), 'hiding changed the target'
        assert not torch.allclose(hidden[name]['observation.state'], shown[name]['observation.state'])
        assert shown[name]['task'] == recorded[name]['task'] == phase.PROMPT, 'task text changed'
        print('round trip %-8s (%-14s): max error %.1e rad; wrong statistics would give >= %.2f rad'
              % (name, phase.REPS[rep], error, min(others)))
    print('hidden state: same targets; task text unchanged; frames per phase', record['frames_per_phase'])


def check_overfit(path):
    import eval_1223 as E
    import eval_fp32rel
    import eval_self
    import fp32rel

    record = json.loads((Path(path) / 'phase.json').read_text())
    kept = json.loads((Path(path) / 'train_config.json').read_text())['dataset']['episodes']
    fp32rel.install_fp32()
    E.P.load_policy = eval_fp32rel.verified_loader(eval_fp32rel.expert_tensors(path))
    policy = E.P.load_policy(path)
    pre, post = E.make_pre_post_processors(policy.config, pretrained_path=path)
    info = E.load_info(E.TRAIN)
    data = E.LeRobotDataset('local/overfit', root=E.TRAIN, video_backend='pyav', delta_timestamps=TIMES)
    right, total, errors, wrong = 0, 0, [], []
    for episode in kept:
        start = int(np.nonzero(np.array(data.hf_dataset['episode_index']) == episode)[0][0])
        table = record['phases'][str(episode)]
        for p, name in enumerate(phase.NAMES):
            frames = [t for t, q in enumerate(table) if q == p]
            for frame in frames[len(frames) // 4::max(len(frames) // 4, 1)][:3]:       # away from the phase borders
                sample = data[start + frame]
                sample['observation.state'] = sample['observation.state'].reshape(-1)
                output = eval_self.predict(policy, pre, post, sample, E.P.SEED)
                state = sample['observation.state'].numpy()
                joints, rep = phase_self.decode(output, state, record)
                right, total = right + (rep == phase.REP_OF[p]), total + 1
                action = info[episode]['action']
                target = action[np.minimum(frame + np.arange(phase.CHUNK), len(action) - 1)]
                side, arm = ('r', slice(8, 15)) if phase.REP_OF[p] == 2 else ('l', slice(0, 7))
                cm = lambda j: float(np.linalg.norm(E.tip_cm(side, j[:, arm]) - E.tip_cm(side, target[:, arm]),  # noqa: E731
                                                    axis=1).mean())
                errors.append(cm(joints))
                if phase.REP_OF[p]:
                    wrong.append(cm(phase.to_joints(output[:, :16], 0, state, record)))
    print('[self] overfit: flags agree on %d of %d frames; hand error %.1f cm decoded by the flags, %.1f cm on the relative '
          'frames if read as absolute' % (right, total, np.mean(errors), np.mean(wrong)))
    assert right >= 0.9 * total, 'the flags were not learned'


if __name__ == '__main__':
    check_data(sys.argv[2]) if sys.argv[1] == 'data' else check_overfit(sys.argv[2])
