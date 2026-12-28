"""eval_lora.py with the adapter rank read from the checkpoint itself, so any rank is scored with its own.

usage: eval_lora_rank.py CHECKPOINT_DIR(pretrained_model) OUT_JSON
"""
import os
import runpy
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from safetensors import safe_open  # noqa: E402

import lora  # noqa: E402


def stored_rank(checkpoint):
    """Rows of the down projections in the file; all adapters must agree."""
    with safe_open(str(Path(checkpoint) / 'model.safetensors'), framework='pt') as file:
        ranks = {file.get_slice(k).get_shape()[0] for k in file.keys()
                 if k.startswith('vision_lora.') and k.endswith('down.weight')}
    assert len(ranks) == 1, 'adapter ranks in %s: %s' % (checkpoint, sorted(ranks))
    return ranks.pop()


if __name__ == '__main__':
    lora.RANK = stored_rank(sys.argv[1])
    print('[lora] eval: rank %d from the checkpoint' % lora.RANK, flush=True)
    runpy.run_path(os.path.join(HERE, 'eval_lora.py'), run_name='__main__')
