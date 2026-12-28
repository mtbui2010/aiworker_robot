"""eval_self.py for a checkpoint that also has the vision adapters: they are attached and verified at every load.

usage: eval_self_lora.py CHECKPOINT_DIR(pretrained_model) OUT_JSON
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import eval_lora  # noqa: E402,F401  (installs the adapters and verifies them at every load)
import eval_self  # noqa: E402

if __name__ == '__main__':
    eval_self.main(sys.argv[1], sys.argv[2])
