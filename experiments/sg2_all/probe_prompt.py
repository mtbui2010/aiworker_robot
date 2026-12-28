"""Run one of the existing offline probes (analysis/probe_grasp.py, probe_object.py, probe_cm.py, probe_ckpt.py) with another prompt.

usage: PROBE_PROMPT="bin the bottle" probe_prompt.py MODULE CHECKPOINT_DIR OUT
The probes send probe_ckpt.PROMPT ("bin the green bottle", the v5 task) with every ask; the models trained on sg2_bin_all only
saw "bin the bottle". This sets that module global before the probe runs; the analysis files and the old results are unchanged.
The data probed is the original v5 set (probe_ckpt.DATA) and its held-out episodes (probe_ckpt.VAL).
"""
import importlib
import os
import sys

sys.path.insert(0, __import__('os').path.expandvars('$FT_ROOT/analysis'))
import probe_ckpt  # noqa: E402

probe_ckpt.PROMPT = os.environ.get('PROBE_PROMPT', probe_ckpt.PROMPT)

if __name__ == '__main__':
    module_name, checkpoint, out = sys.argv[1:4]
    probe = importlib.import_module(module_name)
    print('probe %s | prompt "%s" | data %s | held-out %s' % (module_name, probe_ckpt.PROMPT, probe_ckpt.DATA, probe_ckpt.VAL), flush=True)
    probe.main(checkpoint, out)
