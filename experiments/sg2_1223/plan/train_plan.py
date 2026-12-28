"""lerobot-train for the co-training experiments: ../train_save_at.py (state hiding, checkpoints at chosen steps) plus three
switches, each off unless its variable is set. The installed lerobot is not edited: its names are replaced at run time.

  PLAN_REAL_EPISODES  number of leading episodes of the aggregated set that are real (required)
  PLAN_REAL_SHARE     average fraction of real samples per batch (unset = natural mix, the stock sampler)
  PLAN_DOMAIN_SUFFIX  text appended to the task of sim samples in training; real samples and serving keep the plain task
  PLAN_ALIGN_WEIGHT   weight of an MMD loss between real and sim image features after the expert's cross-attention k/v
                      projections (the trained layers that read the frozen image features); 0 = measure and log only
  PLAN_ALIGN_PROBE    1 = also print the gradient norms of the action loss and of the MMD loss on those projections

usage: python train_plan.py --config_path=...
Everything is installed at import time, so spawned dataloader workers (which re-import this file) get the same patches.
"""
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import torch  # noqa: E402

import train_save_at  # noqa: E402,F401  (installs state hiding and the save steps)
import lerobot.scripts.lerobot_train as lerobot_train  # noqa: E402
from lerobot.datasets.lerobot_dataset import LeRobotDataset  # noqa: E402
from lerobot.datasets.sampler import EpisodeAwareSampler  # noqa: E402

REAL_EPISODES = int(os.environ['PLAN_REAL_EPISODES'])
REAL_SHARE = float(os.environ['PLAN_REAL_SHARE']) if os.environ.get('PLAN_REAL_SHARE') else None
SUFFIX = os.environ.get('PLAN_DOMAIN_SUFFIX', '')
ALIGN_WEIGHT = float(os.environ['PLAN_ALIGN_WEIGHT']) if os.environ.get('PLAN_ALIGN_WEIGHT') else None
ALIGN_PROBE = os.environ.get('PLAN_ALIGN_PROBE') == '1'
STATS_EVERY = int(os.environ.get('PLAN_STATS_EVERY', '500'))


# ---- domain label: only the training dataset has image transforms, as in train_statedrop ----
_inner_getitem = LeRobotDataset.__getitem__


def _getitem_with_label(self, idx):
    item = _inner_getitem(self, idx)
    if self.image_transforms is not None and int(item['episode_index']) >= REAL_EPISODES:
        item['task'] = item['task'] + SUFFIX
    return item


if SUFFIX:
    LeRobotDataset.__getitem__ = _getitem_with_label


# ---- real/sim ratio: each draw picks the domain first, then the next frame of that domain's own shuffle ----
class DomainRatioSampler(EpisodeAwareSampler):
    def _iter_epoch(self, epoch, start):
        generator = self._epoch_generator(epoch)
        total, real = self._num_frames, int(self._cum_lengths[REAL_EPISODES - 1])

        def shuffled(first, size):
            while True:
                for k in torch.randperm(size, generator=generator).tolist():
                    yield first + k

        real_frames, sim_frames = shuffled(0, real), shuffled(real, total - real)
        picks = (torch.rand(total, generator=generator) < REAL_SHARE).tolist()
        for is_real in picks[start:]:
            yield self._frame_index(next(real_frames if is_real else sim_frames))


if REAL_SHARE is not None:
    lerobot_train.EpisodeAwareSampler = DomainRatioSampler


# ---- report what really reaches the model: real share and the tokens of each distinct task text ----
_inner_update = lerobot_train.update_policy
_seen = dict(real=0, total=0, steps=0, tasks={})


def _update_with_stats(train_metrics, policy, batch, *args, **kwargs):
    real = batch['episode_index'] < REAL_EPISODES
    _seen['real'] += int(real.sum())
    _seen['total'] += real.numel()
    _seen['steps'] += 1
    for row, task in enumerate(batch['task']):
        if task not in _seen['tasks']:
            mask = batch['observation.language.attention_mask'][row].bool()
            tokens = batch['observation.language.tokens'][row][mask].tolist()
            _seen['tasks'][task] = tokens
            print('[plan] task %r (first seen on a %s sample) tokens %s' % (task, 'real' if bool(real[row]) else 'sim', tokens), flush=True)
    result = _inner_update(train_metrics, policy, batch, *args, **kwargs)
    if _seen['steps'] % STATS_EVERY == 0:
        print('[plan] step %d: real share %.3f over %d samples' % (_seen['steps'], _seen['real'] / _seen['total'], _seen['total']),
              flush=True)
    return result


lerobot_train.update_policy = _update_with_stats


# ---- feature alignment ----
def mmd(x, y):
    """Unbiased multi-kernel RBF MMD^2 of two feature sets; bandwidth = median distance of this batch."""
    z = torch.cat([x, y])
    d2 = torch.cdist(z, z).pow(2)
    off = ~torch.eye(len(z), dtype=torch.bool, device=z.device)
    sigma2 = d2[off].median().detach().clamp_min(1e-12)
    k = sum(torch.exp(-d2 / (scale * sigma2)) for scale in (0.5, 1.0, 2.0)) / 3
    m, n = len(x), len(y)
    within_x = (k[:m, :m].sum() - k[:m, :m].diagonal().sum()) / (m * (m - 1))
    within_y = (k[m:, m:].sum() - k[m:, m:].diagonal().sum()) / (n * (n - 1))
    return within_x + within_y - 2 * k[:m, m:].mean()


def install_alignment():
    from lerobot.policies.smolvla.modeling_smolvla import SmolVLAPolicy

    captured, image_tokens, weights = [], [], []
    inner_forward = SmolVLAPolicy.forward

    def hook_layers(policy):
        model = policy.model.vlm_with_expert
        model.get_vlm_model().connector.register_forward_hook(lambda _m, _i, out: image_tokens.append(out.shape[1]))
        every = policy.config.self_attn_every_n_layers
        for index, layer in enumerate(model.lm_expert.layers):
            if index % every:  # the cross-attention layers: their k/v projections read the image features
                for projection in (layer.self_attn.k_proj, layer.self_attn.v_proj):
                    projection.register_forward_hook(lambda _m, _i, out: captured.append(out))
                    weights.append(projection.weight)
        print('[plan] alignment on %d cross-attention projections, weight %g' % (len(weights), ALIGN_WEIGHT), flush=True)

    def forward(self, batch, *args, **kwargs):
        if not self.training:
            return inner_forward(self, batch, *args, **kwargs)
        if not weights:
            hook_layers(self)
        captured.clear()
        image_tokens.clear()
        loss, output = inner_forward(self, batch, *args, **kwargs)
        real = batch['episode_index'] < REAL_EPISODES
        n_image = sum(image_tokens)  # images are the first tokens of the prefix
        action_loss = loss.item()
        align = loss.new_zeros(())
        if 2 <= int(real.sum()) <= len(real) - 2:
            features = [torch.nn.functional.normalize(out[:, :n_image].float().mean(1), dim=-1) for out in captured]
            align = torch.stack([mmd(f[real], f[~real]) for f in features]).mean()
            if ALIGN_PROBE:
                norm = lambda value: torch.cat([g.flatten() for g in torch.autograd.grad(value, weights, retain_graph=True)]).norm()  # noqa: E731
                print('[plan] probe action_loss %.4f mmd %.4f grad_action %.4g grad_mmd %.4g n_real %d n_image %d'
                      % (action_loss, align.item(), norm(loss), norm(align), int(real.sum()), n_image), flush=True)
        output['action_loss'] = action_loss
        output['align_mmd'] = align.item()
        return loss + ALIGN_WEIGHT * align, output

    SmolVLAPolicy.forward = forward


if ALIGN_WEIGHT is not None:
    install_alignment()

if __name__ == '__main__':
    print('[plan] real episodes %d | real share %s | sim suffix %r | align weight %s'
          % (REAL_EPISODES, 'natural' if REAL_SHARE is None else REAL_SHARE, SUFFIX, ALIGN_WEIGHT), flush=True)
    lerobot_train.main()
