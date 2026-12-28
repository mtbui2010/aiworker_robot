"""../eval_1223.py for a checkpoint trained by train_lora.py: same measures, with the vision adapters attached and verified.

usage: eval_lora.py CHECKPOINT_DIR(pretrained_model) OUT_JSON
Fails if the adapters in the file are not the ones in the loaded policy, or if they were never trained.
"""
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from safetensors import safe_open

import eval_1223  # noqa: E402
import lora  # noqa: E402

lora.install()
inner_load = eval_1223.P.load_policy


def load_verified(path):
    policy = inner_load(path)
    loaded = {k: v.cpu() for k, v in policy.vision_lora.state_dict().items()}
    with safe_open(str(Path(path) / 'model.safetensors'), framework='pt') as file:
        stored = {k[len('vision_lora.'):]: file.get_tensor(k) for k in file.keys() if k.startswith('vision_lora.')}
    assert stored.keys() == loaded.keys(), 'adapter keys differ: %d in file, %d in policy' % (len(stored), len(loaded))
    assert all(bool((stored[k] == loaded[k]).all()) for k in stored), 'adapter weights were not loaded'
    up = sum(v.norm().item() for k, v in loaded.items() if k.endswith('up.weight'))
    assert up > 0, 'adapter output weights are all zero: not trained'
    print('[lora] eval: %d adapter tensors loaded, sum of up-weight norms %.4f' % (len(loaded), up), flush=True)
    return policy


eval_1223.P.load_policy = load_verified

if __name__ == '__main__':
    eval_1223.main(sys.argv[1], sys.argv[2])
