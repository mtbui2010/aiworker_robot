"""LoRA on the attention projections of SmolVLA's vision tower, attached at run time (lerobot is not edited).

The adapters are a submodule of the policy (`vision_lora`), so they are trained with the policy's own optimizer and saved in its
model.safetensors next to the unchanged base weights. A loader without install() ignores those keys and silently runs the policy
without the adapter.
"""
import torch
from torch import nn
from torch.utils.checkpoint import checkpoint

TARGETS = ('q_proj', 'k_proj', 'v_proj', 'out_proj')
RANK = 16  # alpha = rank, so the adapter output is not rescaled


class Adapter(nn.Module):
    def __init__(self, inputs, outputs):
        super().__init__()
        self.down = nn.Linear(inputs, RANK, bias=False)
        self.up = nn.Linear(RANK, outputs, bias=False)
        nn.init.zeros_(self.up.weight)  # starts as the base model

    def add(self, _module, inputs, output):
        return output + self.up(self.down(inputs[0].float())).to(output.dtype)


def recomputed(forward):
    """Gradient checkpointing of one vision layer: same results, its activations are recomputed in the backward pass instead of
    stored (training through the whole tower would not fit the GPU otherwise; the tower stays in eval mode)."""
    def run(*args, **kwargs):
        if torch.is_grad_enabled():
            return checkpoint(forward, *args, use_reentrant=False, **kwargs)
        return forward(*args, **kwargs)
    return run


def attach(policy):
    vision = policy.model.vlm_with_expert.get_vlm_model().vision_model
    adapters = nn.ModuleDict()
    for name, module in vision.named_modules():
        if isinstance(module, nn.Linear) and name.split('.')[-1] in TARGETS and 'self_attn' in name:
            adapter = Adapter(module.in_features, module.out_features).to(module.weight.device)  # float32 on a bf16 tower
            module.register_forward_hook(adapter.add)
            adapters[name.replace('.', '_')] = adapter
    for layer in vision.encoder.layers:
        layer.forward = recomputed(layer.forward)
    policy.vision_lora = adapters
    print('[lora] %d vision modules (%s), rank %d, %d adapter parameters'
          % (len(adapters), ','.join(TARGETS), RANK, sum(p.numel() for p in adapters.parameters())), flush=True)


def install():
    """Every SmolVLAPolicy built from now on has the adapters, also before its checkpoint is loaded."""
    from lerobot.policies.smolvla.modeling_smolvla import SmolVLAPolicy

    inner_init = SmolVLAPolicy.__init__

    def init(self, *args, **kwargs):
        inner_init(self, *args, **kwargs)
        attach(self)

    SmolVLAPolicy.__init__ = init
