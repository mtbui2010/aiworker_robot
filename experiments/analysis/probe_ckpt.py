"""Offline probe of one pi0.5 checkpoint on the 8 validation episodes of sg2_bin_v5_green (no robot, no vlaserve).

For each validation episode and each of 3 moments (start, 1/3, 2/3) it asks the policy for an action chunk:
  base   : the real frames, noise seed S
  noise  : the real frames, noise seed S+1                    -> the flow-matching noise floor
  swap   : head camera replaced by the head frame of ANOTHER validation episode at the same moment (bottle and box elsewhere)
Reported (mean abs difference over the chunk, 16 joints, radians):
  swap_effect = |swap - base|: base and swap share the same noise seed, so this is the pure effect of the other scene (0 = the
  policy ignores the head camera); noise_floor = |noise - base| uses another seed, shown only as a size reference (it is NOT
  a threshold for swap_effect); gt_error = |base - recorded actions| (accuracy); rel = swap_effect / gt_error.
usage: probe_ckpt.py CHECKPOINT_DIR(pretrained_model) OUT_JSON
"""
import json
import os
import sys
from pathlib import Path

import numpy as np
import torch

FT = Path(__import__('os').path.expandvars('$FT_ROOT'))
# PROBE_VARIANT=coords|mask|both reads the matching dataset variant (state with bottle position, masked head image)
DATA = FT / ('data_v5/lerobot/sg2_bin_v5_green' + ('_' + os.environ['PROBE_VARIANT'] if os.environ.get('PROBE_VARIANT') else ''))
VAL = [3, 10, 17, 25, 32, 39, 46, 54]
PROMPT = 'bin the green bottle'
CHUNK = 50
FPS = 15
MOMENTS = (0.0, 1 / 3, 2 / 3)
SEED = 1234

from lerobot.datasets.lerobot_dataset import LeRobotDataset  # noqa: E402
from lerobot.policies.factory import make_pre_post_processors  # noqa: E402
from lerobot.policies.pi05.modeling_pi05 import PI05Policy  # noqa: E402


def load_policy(path):
    """Full checkpoints load directly; a LoRA checkpoint is an adapter on top of its base policy."""
    if (Path(path) / 'adapter_config.json').exists():
        from peft import PeftConfig, PeftModel
        peft_config = PeftConfig.from_pretrained(path)
        # the adapter folder holds the training-time config (our camera names, state size); the base repo's own config does not
        from lerobot.configs.policies import PreTrainedConfig
        policy = PI05Policy.from_pretrained(peft_config.base_model_name_or_path, config=PreTrainedConfig.from_pretrained(path))
        policy = PeftModel.from_pretrained(policy, path, config=peft_config).merge_and_unload()
    elif json.loads((Path(path) / 'config.json').read_text()).get('type') == 'act':
        from lerobot.policies.act.modeling_act import ACTPolicy
        policy = ACTPolicy.from_pretrained(path)
    elif json.loads((Path(path) / 'config.json').read_text()).get('type') == 'smolvla':
        from lerobot.policies.smolvla.modeling_smolvla import SmolVLAPolicy
        policy = SmolVLAPolicy.from_pretrained(path)
    else:
        policy = PI05Policy.from_pretrained(path)
    return policy.to('cuda').eval()


def chunk(policy, pre, post, sample, head_override=None, seed=SEED, overrides=None):
    """Action chunk (radians) for `sample`; `overrides` = {observation key: tensor} replaces those inputs (other episode's data)."""
    batch = {k: v.unsqueeze(0) for k, v in sample.items() if isinstance(v, torch.Tensor) and k.startswith('observation.')}
    if head_override is not None:
        batch['observation.images.head'] = head_override.unsqueeze(0)
    for key, value in (overrides or {}).items():
        batch[key] = value.unsqueeze(0)
    batch['task'] = [PROMPT]
    torch.manual_seed(seed)
    with torch.no_grad():
        out = policy.predict_action_chunk(pre(batch))
        return post(out)[0, :CHUNK, :16].float().cpu().numpy()


def main(path, out_json):
    policy = load_policy(path)
    pre, post = make_pre_post_processors(policy.config, pretrained_path=path)
    data = LeRobotDataset('local/sg2_bin_v5_green', root=DATA, episodes=VAL,
                          delta_timestamps={'action': [i / FPS for i in range(CHUNK)]})
    starts = {}
    for i in range(len(data)):
        ep = int(data.hf_dataset[i]['episode_index'])
        starts.setdefault(ep, [i, i])[1] = i
    rows = []
    for e, ep in enumerate(VAL):
        first, last = starts[ep]
        other = VAL[(e + 1) % len(VAL)]
        for m in MOMENTS:
            idx = first + int(m * (last - first - CHUNK))
            sample = data[idx]
            o_first, o_last = starts[other]
            other_sample = data[o_first + int(m * (o_last - o_first - CHUNK))]
            base = chunk(policy, pre, post, sample)
            noise = chunk(policy, pre, post, sample, seed=SEED + 1)
            swap = chunk(policy, pre, post, sample, head_override=other_sample['observation.images.head'])
            gt = sample['action'][:CHUNK, :16].numpy()
            # calibration numbers (same seed as base): all three cameras swapped, only the joint state swapped, and the true
            # difference between the recorded actions of the two episodes (what a policy that fully follows the scene would show)
            cams = {k: other_sample[k] for k in other_sample if k.startswith('observation.images.')}
            swap_all = chunk(policy, pre, post, sample, overrides=cams)
            swap_state = chunk(policy, pre, post, sample, overrides={'observation.state': other_sample['observation.state']})
            other_gt = other_sample['action'][:CHUNK, :16].numpy()
            rows.append(dict(ep=ep, moment=round(m, 2),
                             noise=float(np.abs(noise - base).mean()), swap=float(np.abs(swap - base).mean()),
                             swap_all=float(np.abs(swap_all - base).mean()), swap_state=float(np.abs(swap_state - base).mean()),
                             true_diff=float(np.abs(other_gt - gt).mean()),
                             gt_error=float(np.abs(base - gt).mean())))
    noise = np.mean([r['noise'] for r in rows])
    swap = np.mean([r['swap'] for r in rows])
    extra = {k: float(np.mean([r[k] for r in rows])) for k in ('swap_all', 'swap_state', 'true_diff')}
    gt_error = float(np.mean([r['gt_error'] for r in rows]))
    summary = dict(checkpoint=str(path), noise_floor=noise, swap_effect=swap, rel=swap / gt_error, gt_error=gt_error, **extra, rows=rows)
    Path(out_json).write_text(json.dumps(summary, indent=1))
    print('%s swap_effect %.4f swap_all %.4f swap_state %.4f true_diff %.4f gt_error %.4f (other-seed noise %.4f)' % (
        path, swap, extra['swap_all'], extra['swap_state'], extra['true_diff'], gt_error, noise))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
