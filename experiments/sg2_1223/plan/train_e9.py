"""train_plan.py (imported, not changed) with the phase-weighted sampler of E9.

  PLAN_PHASE_WEIGHTS  .npy of integer weights per frame (build_phase.py); required
  PLAN_REAL_EPISODES, PLAN_REAL_SHARE  as in train_plan.py; without a share the whole set is one group

An epoch of a group is a shuffle of its frames with each frame listed `weight` times. With a real share, every draw picks the
group first, so the weights only move probability inside the real group and inside the sim group.
usage: python train_e9.py --config_path=...
"""
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np  # noqa: E402
import torch  # noqa: E402

import train_plan  # noqa: E402  (state hiding, save steps, real-share report)

lerobot_train = train_plan.lerobot_train
WEIGHTS = torch.from_numpy(np.load(os.environ['PLAN_PHASE_WEIGHTS']).astype(np.int64))


class PhaseSampler(train_plan.EpisodeAwareSampler):
    def _iter_epoch(self, epoch, start):
        generator = self._epoch_generator(epoch)
        total = self._num_frames
        assert total == len(WEIGHTS), 'weights are for another set'

        def shuffled(first, end):
            frames = torch.repeat_interleave(torch.arange(first, end), WEIGHTS[first:end])
            while True:
                yield from frames[torch.randperm(len(frames), generator=generator)].tolist()

        if train_plan.REAL_SHARE is None:
            stream = shuffled(0, total)
            positions = (next(stream) for _ in range(total))
        else:
            real = int(self._cum_lengths[train_plan.REAL_EPISODES - 1])
            real_frames, sim_frames = shuffled(0, real), shuffled(real, total)
            picks = (torch.rand(total, generator=generator) < train_plan.REAL_SHARE).tolist()
            positions = (next(real_frames if is_real else sim_frames) for is_real in picks)
        for count, position in enumerate(positions):
            if count >= start:
                yield self._frame_index(position)


lerobot_train.EpisodeAwareSampler = PhaseSampler

_inner_update = lerobot_train.update_policy
_seen = dict(weighted=0, total=0, steps=0)


def _update_with_phase_stats(train_metrics, policy, batch, *args, **kwargs):
    index = batch['index'].cpu()
    _seen['weighted'] += int((WEIGHTS[index] > 1).sum())
    _seen['total'] += index.numel()
    _seen['steps'] += 1
    if _seen['steps'] % train_plan.STATS_EVERY == 0:
        print('[plan] step %d: weighted-frame share %.3f over %d samples'
              % (_seen['steps'], _seen['weighted'] / _seen['total'], _seen['total']), flush=True)
    return _inner_update(train_metrics, policy, batch, *args, **kwargs)


lerobot_train.update_policy = _update_with_phase_stats

if __name__ == '__main__':
    print('[plan] phase weights %s | real share %s' % (os.environ['PLAN_PHASE_WEIGHTS'], train_plan.REAL_SHARE), flush=True)
    lerobot_train.main()
