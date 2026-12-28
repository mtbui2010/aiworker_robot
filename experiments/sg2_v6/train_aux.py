"""SmolVLA training with state hiding (train_statedrop) plus an auxiliary task: from the VLM prefix (cameras + language), predict
where the green bottle is in the first head frame. The task forces the visual part to keep the bottle position.

usage: python train_aux.py --config_path=...      (same arguments as lerobot-train; env AUX_BOTTLE_W = loss weight, default 0.1, 0 = off)
- The target comes from analysis/out/bottle_map.json, looked up by the sample's episode_index.
- The head lives in the policy only while training: its weights are removed from the saved state dict, so a checkpoint loads
  as a plain SmolVLA (probes and serving are unchanged). A resumed run restarts the head from its fresh weights.
"""
import json
import os

import torch
import torch.nn as nn
import train_statedrop  # noqa: F401  (importing it installs the state hiding)
from lerobot.policies.smolvla import modeling_smolvla as M
from lerobot.scripts.lerobot_train import main

WEIGHT = float(os.environ.get('AUX_BOTTLE_W', '0.1'))
MAP = os.environ.get('AUX_BOTTLE_MAP', __import__('os').path.expandvars('$FT_ROOT/analysis/out/bottle_map.json'))
HEAD_PREFIX = 'aux_head.'


def _target_table():
    """Per episode (x, y) of the bottle in the head image, shifted and scaled to about -1..1."""
    rows = json.load(open(MAP))['rows']
    return {int(r['ep']): ((r['blob'][0] - 228.0) / 150.0, (r['blob'][1] - 366.0) / 50.0) for r in rows}


class BottleHead(nn.Module):
    """One learned query attends over the prefix tokens, then a small MLP gives (x, y)."""

    def __init__(self, width):
        super().__init__()
        self.query = nn.Parameter(torch.randn(width) / width ** 0.5)
        self.mlp = nn.Sequential(nn.Linear(width, 256), nn.GELU(), nn.Linear(256, 2))

    def forward(self, tokens, valid):
        tokens = tokens.float()
        scores = (tokens @ self.query).masked_fill(~valid, float('-inf'))
        pooled = (scores.softmax(dim=1).unsqueeze(-1) * tokens).sum(dim=1)
        return self.mlp(pooled)


_TARGETS = _target_table()
_calls = [0]            # counts the training calls, to print the auxiliary loss now and then
_original_init = M.SmolVLAPolicy.__init__
_original_model_forward = M.VLAFlowMatching.forward
_original_policy_forward = M.SmolVLAPolicy.forward


def _init_with_head(self, *args, **kwargs):
    _original_init(self, *args, **kwargs)
    width = self.model.vlm_with_expert.get_vlm_model().text_model.config.hidden_size
    self.aux_head = BottleHead(width)
    # keep the head out of the saved checkpoint, and tolerate its absence when a checkpoint is loaded
    self._register_state_dict_hook(_drop_head)
    self._register_load_state_dict_pre_hook(_fill_missing_head, with_module=True)


def _drop_head(module, state_dict, prefix, local_metadata):
    for key in [k for k in state_dict if k.startswith(prefix + HEAD_PREFIX)]:
        del state_dict[key]


def _fill_missing_head(module, state_dict, prefix, *args):
    for key, value in module.aux_head.state_dict().items():
        state_dict.setdefault(prefix + HEAD_PREFIX + key, value)


def _model_forward_keep_prefix(self, images, img_masks, lang_tokens, lang_masks, state, actions, noise=None, time=None):
    """The original flow-matching forward, with the VLM prefix output kept in self._prefix for the auxiliary loss."""
    if WEIGHT <= 0 or not self.training:
        self._prefix = None
        return _original_model_forward(self, images, img_masks, lang_tokens, lang_masks, state, actions, noise, time)
    original_joint, original_prefix = self.vlm_with_expert.forward, self.embed_prefix

    def spy_prefix(*args, **kwargs):
        embs, pad, att = original_prefix(*args, **kwargs)
        self._prefix_pad = pad.bool()
        return embs, pad, att

    def spy_joint(*args, **kwargs):
        out, cache = original_joint(*args, **kwargs)
        self._prefix = out[0]
        return out, cache

    self.vlm_with_expert.forward, self.embed_prefix = spy_joint, spy_prefix
    try:
        return _original_model_forward(self, images, img_masks, lang_tokens, lang_masks, state, actions, noise, time)
    finally:
        # drop the instance attributes so the class methods are used again
        del self.vlm_with_expert.forward, self.embed_prefix


def _policy_forward_with_aux(self, batch, noise=None, time=None, reduction='mean'):
    loss, info = _original_policy_forward(self, batch, noise=noise, time=time, reduction=reduction)
    prefix = getattr(self.model, '_prefix', None)
    if WEIGHT <= 0 or prefix is None or 'episode_index' not in batch:
        return loss, info
    episodes = batch['episode_index'].reshape(-1).tolist()
    target = torch.tensor([_TARGETS[int(e)] for e in episodes], dtype=torch.float32, device=prefix.device)
    self.aux_head.to(prefix.device)
    aux = ((self.aux_head(prefix, self.model._prefix_pad) - target) ** 2).mean()
    info['aux_bottle_loss'] = aux.item()
    _calls[0] += 1
    if _calls[0] % 25 == 1:
        print('aux bottle loss %.4f (flow loss %.4f), call %d' % (aux.item(), float(loss.mean().item()), _calls[0]), flush=True)
    return loss + WEIGHT * aux, info          # with reduction "none" the loss is per sample; the added term is a scalar


M.SmolVLAPolicy.__init__ = _init_with_head
M.VLAFlowMatching.forward = _model_forward_keep_prefix
M.SmolVLAPolicy.forward = _policy_forward_with_aux

if __name__ == '__main__':
    print('state hiding %.2f, auxiliary bottle task weight %.3f' % (train_statedrop.P, WEIGHT), flush=True)
    main()
