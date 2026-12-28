"""../eval_1223.py for a checkpoint of train_lora_both.py: vision and expert adapters attached and verified.

usage: eval_lora_both.py CHECKPOINT_DIR(pretrained_model) OUT_JSON
Fails if either adapter set in the file differs from the one in the loaded policy, or was never trained.
"""
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

import eval_1223  # noqa: E402
import lora  # noqa: E402
import lora_expert  # noqa: E402
from eval_lora_rank import stored_rank  # noqa: E402

inner_load = eval_1223.P.load_policy


def load_verified(path):
    policy = inner_load(path)
    for part in ('vision_lora', 'expert_lora'):
        loaded = {k: v.cpu() for k, v in getattr(policy, part).state_dict().items()}
        stored = lora_expert.stored(path, part)
        assert stored and stored.keys() == loaded.keys(), '%s keys differ: %d in file, %d in policy' % (
            part, len(stored), len(loaded))
        assert all(bool((stored[k] == loaded[k]).all()) for k in stored), '%s weights were not loaded' % part
        up = sum(v.norm().item() for k, v in loaded.items() if k.endswith('up.weight'))
        assert up > 0, '%s output weights are all zero: not trained' % part
        print('[lora] eval: %s %d adapter tensors loaded, sum of up-weight norms %.4f' % (part, len(loaded), up), flush=True)
    return policy


eval_1223.P.load_policy = load_verified

if __name__ == '__main__':
    lora.RANK = stored_rank(sys.argv[1])  # both adapter sets are trained with one rank
    lora_expert.install()
    eval_1223.main(sys.argv[1], sys.argv[2])
