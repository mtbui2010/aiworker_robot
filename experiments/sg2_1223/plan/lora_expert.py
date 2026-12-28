"""LoRA on the action expert of SmolVLA, on top of lora.py's adapters on the vision tower.

Frozen: every weight of the expert (lm_expert: attention, MLP and normalisation layers) as loaded from the pretrained base.
LoRA: every linear layer of its blocks (q/k/v/o_proj, gate/up/down_proj), saved as `expert_lora` in model.safetensors.
Trained fully, as before: state_proj, action_in_proj, action_out_proj, action_time_mlp_in/out. A loader without install()
ignores the adapter keys and silently runs the base expert.
"""
from pathlib import Path

from safetensors import safe_open
from torch import nn

import lora

PROJECTIONS = ('state_proj', 'action_in_proj', 'action_out_proj', 'action_time_mlp_in', 'action_time_mlp_out')


def attach(policy):
    expert = policy.model.vlm_with_expert.lm_expert
    expert.requires_grad_(False)
    adapters = nn.ModuleDict()
    for name, module in expert.layers.named_modules():
        if isinstance(module, nn.Linear):
            adapter = lora.Adapter(module.in_features, module.out_features).to(module.weight.device)
            module.register_forward_hook(adapter.add)
            adapters[name.replace('.', '_')] = adapter
    policy.expert_lora = adapters
    print('[lora] %d expert modules, rank %d, %d adapter parameters'
          % (len(adapters), lora.RANK, sum(p.numel() for p in adapters.parameters())), flush=True)


def install():
    """Vision and expert adapters on every SmolVLAPolicy built from now on."""
    from lerobot.policies.smolvla.modeling_smolvla import SmolVLAPolicy

    lora.install()
    inner_init = SmolVLAPolicy.__init__

    def init(self, *args, **kwargs):
        inner_init(self, *args, **kwargs)
        attach(self)

    SmolVLAPolicy.__init__ = init


def report(policy):
    """Trainable and frozen parameter counts per part of the model."""
    counts = {}
    for name, p in policy.named_parameters():
        if name.startswith(('vision_lora', 'expert_lora')):
            part = name.split('.')[0]
        elif '.lm_expert.' in name:
            part = 'expert_base'
        elif '.vlm.' in name:
            part = 'vlm'
        else:
            part = next((q for q in PROJECTIONS if '.%s.' % q in '.' + name), 'other')
        key = (part, 'trainable' if p.requires_grad else 'frozen')
        counts[key] = counts.get(key, 0) + p.numel()
    for (part, state), n in sorted(counts.items()):
        print('[lora] %s %s: %d' % (part, state, n), flush=True)
    print('[lora] trainable total: %d' % sum(n for (_, s), n in counts.items() if s == 'trainable'), flush=True)


def stored(checkpoint, prefix):
    """{adapter key: tensor} of one adapter set in a checkpoint."""
    with safe_open(str(Path(checkpoint) / 'model.safetensors'), framework='pt') as file:
        return {k[len(prefix) + 1:]: file.get_tensor(k) for k in file.keys() if k.startswith(prefix + '.')}
