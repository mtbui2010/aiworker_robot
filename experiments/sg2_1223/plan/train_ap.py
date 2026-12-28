"""Wrapper for the ACT and pi0.5 runs: train_plan.py (real share, save steps), plus train_e9.py's phase-weighted sampler when
PLAN_PHASE_WEIGHTS is set. Both are imported unchanged.

usage: python train_ap.py --config_path=...
"""
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

if os.environ.get('PLAN_PHASE_WEIGHTS'):
    import train_e9  # noqa: E402,F401  (installs the weighted sampler and its share report)
import train_plan  # noqa: E402

lerobot_train = train_plan.lerobot_train
_inner_update = lerobot_train.update_policy
TOKENS, MASK = 'observation.language.tokens', 'observation.language.attention_mask'


def _update_without_text(train_metrics, policy, batch, *args, **kwargs):
    # train_plan's report reads the text tokens; a policy without text input (ACT) gets empty ones, which it ignores
    if TOKENS not in batch:
        empty = batch['index'].new_zeros((len(batch['index']), 1))
        batch = {**batch, TOKENS: empty, MASK: empty}
    return _inner_update(train_metrics, policy, batch, *args, **kwargs)


lerobot_train.update_policy = _update_without_text

if __name__ == '__main__':
    print('[plan] real episodes %d | real share %s | phase weights %s'
          % (train_plan.REAL_EPISODES, train_plan.REAL_SHARE or 'natural', os.environ.get('PLAN_PHASE_WEIGHTS') or 'none'), flush=True)
    lerobot_train.main()
