"""Merge a pi0.5 LoRA checkpoint (adapter) into its base policy and save a full pretrained_model folder (CPU only).

usage: merge_lora.py ADAPTER_PRETRAINED_MODEL_DIR OUT_DIR
The output holds the merged weights and config plus the saved pre/post-processor files, so a server can load it like any full checkpoint.
"""
import shutil
import sys
from pathlib import Path

from lerobot.configs.policies import PreTrainedConfig
from lerobot.policies.pi05.modeling_pi05 import PI05Policy
from peft import PeftConfig, PeftModel

src, out = Path(sys.argv[1]), Path(sys.argv[2])
peft_config = PeftConfig.from_pretrained(src)
config = PreTrainedConfig.from_pretrained(src)
config.device = 'cpu'
policy = PI05Policy.from_pretrained(peft_config.base_model_name_or_path, config=config)
policy = PeftModel.from_pretrained(policy, src, config=peft_config).merge_and_unload()
out.mkdir(parents=True, exist_ok=True)
policy.save_pretrained(out)
for item in src.iterdir():
    # the processors (normalisation stats, tokenizer step) are not saved by save_pretrained; copy them
    if item.name.startswith('policy_') or item.name == 'train_config.json':
        shutil.copy2(item, out / item.name)
print('merged', src, '->', out, sorted(p.name for p in out.iterdir()))
