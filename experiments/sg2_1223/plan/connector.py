"""Train SmolVLA's vision-to-language connector too (lerobot is not edited).

The base weights are bfloat16, where steps of this learning rate would be lost, so the connector is held in float32: its input
is cast up and its output back. The weights keep their standard names in model.safetensors, so every loader reads them; a
loader without install() rounds them to bfloat16.
"""
from pathlib import Path

from safetensors import safe_open

PREFIX = 'model.vlm_with_expert.vlm.model.connector.'


def attach(policy):
    connector = policy.model.vlm_with_expert.get_vlm_model().connector
    connector.float().requires_grad_(True)
    inner = connector.forward
    connector.forward = lambda x: inner(x.float()).to(x.dtype)
    print('[connector] trainable, float32: %d parameters' % sum(p.numel() for p in connector.parameters()), flush=True)


def install():
    """Every SmolVLAPolicy built from now on has a trainable float32 connector, also before its checkpoint is loaded."""
    from lerobot.policies.smolvla.modeling_smolvla import SmolVLAPolicy

    inner_init = SmolVLAPolicy.__init__

    def init(self, *args, **kwargs):
        inner_init(self, *args, **kwargs)
        attach(self)

    SmolVLAPolicy.__init__ = init


def stored(checkpoint):
    """{full parameter name: tensor} of the connector in a checkpoint."""
    with safe_open(str(Path(checkpoint) / 'model.safetensors'), framework='pt') as file:
        return {k: file.get_tensor(k) for k in file.keys() if k.startswith(PREFIX)}
