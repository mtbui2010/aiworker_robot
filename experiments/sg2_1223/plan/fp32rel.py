"""Two changes to the SmolVLA recipe (lerobot is not edited): a float32 action expert, and relative joint actions.

fp32: the pretrained base loads the expert in bfloat16; it is cast to float32 before training and before loading a checkpoint
(the projections already are float32, the VLM stays bfloat16). Weights keep their standard names.
relative: lerobot's RelativeActionsProcessorStep / AbsoluteActionsProcessorStep, which SmolVLA's pipeline does not have, are
inserted around the normalizer: joint actions are taken relative to the state at the chunk start, the grippers stay absolute.
State hiding must then happen after that step, not in the dataset, so the targets come from the true state.
"""
import sys
from pathlib import Path

import numpy as np
import torch

FT = Path(__import__('os').path.expandvars('$FT_ROOT'))
sys.path.insert(0, str(FT / 'sg2_1223'))

CHUNK = 50
EXCLUDE = ['gripper']                  # substring of the two gripper joint names (indices 7 and 15)
GRIPPERS = (7, 15)
STATE = 'observation.state'


def install_fp32():
    """Every SmolVLAPolicy built from now on has a float32 expert, also before its checkpoint is loaded."""
    from lerobot.policies.smolvla.modeling_smolvla import SmolVLAPolicy

    inner_init = SmolVLAPolicy.__init__

    def init(self, *args, **kwargs):
        inner_init(self, *args, **kwargs)
        expert = self.model.vlm_with_expert.lm_expert
        expert.float()
        print('[fp32] expert cast to float32: %d parameters' % sum(p.numel() for p in expert.parameters()), flush=True)

    SmolVLAPolicy.__init__ = init


def relative_stats(root, episodes, names):
    """Statistics of (action - state at the chunk start) over every chunk step inside the episode; grippers stay absolute."""
    import trim_plan as T

    mask = np.array([0.0 if any(word in n for word in EXCLUDE) else 1.0 for n in names])
    assert tuple(np.nonzero(mask == 0)[0]) == GRIPPERS, 'unexpected absolute dimensions'
    values = []
    for episode, (state, action) in T.load(root).items():
        if episodes is not None and episode not in episodes:
            continue
        index = np.arange(len(state))[:, None] + np.arange(CHUNK)
        relative = action[np.minimum(index, len(state) - 1)] - (state * mask)[:, None]
        values.append(relative[index < len(state)])       # padded steps are not targets
    values = np.concatenate(values)
    return dict(mean=values.mean(0), std=values.std(0), min=values.min(0), max=values.max(0))


def add_steps(pre, post, names):
    """Relative just before the normalizer, absolute just after the unnormalizer."""
    from lerobot.processor import NormalizerProcessorStep, UnnormalizerProcessorStep
    from lerobot.processor.relative_action_processor import AbsoluteActionsProcessorStep, RelativeActionsProcessorStep

    relative = RelativeActionsProcessorStep(enabled=True, exclude_joints=list(EXCLUDE), action_names=list(names))
    at = next(i for i, s in enumerate(pre.steps) if isinstance(s, NormalizerProcessorStep))
    pre.steps = list(pre.steps[:at]) + [relative] + list(pre.steps[at:])
    at = next(i for i, s in enumerate(post.steps) if isinstance(s, UnnormalizerProcessorStep)) + 1
    post.steps = list(post.steps[:at]) + [AbsoluteActionsProcessorStep(enabled=True, relative_step=relative)] \
        + list(post.steps[at:])


def hide_after_relative(probability, mean_state):
    """Training process only: the relative step sees the true state, the model the mean state with this probability."""
    from lerobot.lerobot_types import TransitionKey
    from lerobot.processor.relative_action_processor import RelativeActionsProcessorStep

    inner = RelativeActionsProcessorStep.__call__
    mean = torch.as_tensor(np.asarray(mean_state), dtype=torch.float32)

    def call(self, transition):
        observation = transition.get(TransitionKey.OBSERVATION)
        if transition.get(TransitionKey.ACTION) is None:
            return inner(self, transition)
        state = observation[STATE]                       # (B, D), or (B, 1, D) from the dataset
        current = state[:, -1] if state.ndim == 3 else state
        given = transition.copy()
        given[TransitionKey.OBSERVATION] = {**observation, STATE: current}
        out = inner(self, given)
        hidden = torch.rand(len(state), device=state.device) < probability
        shown = state.clone()
        shown[hidden] = mean.to(state.device, state.dtype)
        out = out.copy()
        out[TransitionKey.OBSERVATION] = {**observation, STATE: shown}
        return out

    RelativeActionsProcessorStep.__call__ = call
