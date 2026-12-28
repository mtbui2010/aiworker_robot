"""../eval_1223.py for checkpoints of train_fp32rel.py: float32 and relative actions are read from the checkpoint and verified.

usage: eval_fp32rel.py CHECKPOINT_DIR(pretrained_model) OUT_JSON
A float32 expert in the file must be float32 and unrounded in the loaded policy; relative processors must be connected, so the
predictions are absolute. A checkpoint trained without some episodes (dataset.episodes) is also scored on those (group strip).
"""
import json
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

import torch  # noqa: E402
from safetensors import safe_open  # noqa: E402

import eval_1223  # noqa: E402
import fp32rel  # noqa: E402


def expert_tensors(path):
    with safe_open(str(Path(path) / 'model.safetensors'), framework='pt') as file:
        return {k: file.get_tensor(k) for k in file.keys() if '.lm_expert.' in k}


def is_relative(path):
    steps = json.loads((Path(path) / 'policy_preprocessor.json').read_text())['steps']
    return any(s.get('registry_name') == 'relative_actions_processor' and s['config']['enabled'] for s in steps)


def verified_loader(stored):
    inner_load = eval_1223.P.load_policy

    def load(path):
        policy = inner_load(path)
        held = dict(policy.named_parameters())
        assert all(held[k].dtype == torch.float32 and torch.equal(held[k].cpu(), v) for k, v in stored.items()), \
            'the expert was not loaded as the stored float32 values'
        finer = sum(int((v != v.bfloat16().float()).sum()) for v in stored.values())
        total = sum(v.numel() for v in stored.values())
        print('[fp32] eval: %d expert tensors float32, %.0f%% of the weights finer than bfloat16' % (
            len(stored), 100 * finer / total), flush=True)
        assert finer > 0.5 * total, 'the weights look rounded to bfloat16'
        return policy

    return load


def main(path, out_json):
    stored = expert_tensors(path)
    if sum(v.dtype == torch.float32 for v in stored.values()) == len(stored):
        fp32rel.install_fp32()
        eval_1223.P.load_policy = verified_loader(stored)
    if is_relative(path):
        inner_processors = eval_1223.make_pre_post_processors

        def checked(*args, **kwargs):
            pre, post = inner_processors(*args, **kwargs)
            absolute = [s for s in post.steps if type(s).__name__ == 'AbsoluteActionsProcessorStep']
            assert absolute and absolute[0].enabled and absolute[0].relative_step in pre.steps, 'absolute step not connected'
            print('[rel] eval: relative and absolute steps connected', flush=True)
            return pre, post

        eval_1223.make_pre_post_processors = checked

    partial = Path(out_json + '.partial')
    eval_1223.main(path, str(partial))
    result = json.loads(partial.read_text())

    kept = json.loads((Path(path) / 'train_config.json').read_text())['dataset']['episodes']
    if kept is not None:
        every = eval_1223.load_info(eval_1223.TRAIN)
        eval_1223.V5, eval_1223.P.VAL = eval_1223.TRAIN, sorted(set(every) - set(kept))
        eval_1223.main(path, str(partial), True)          # its "v5" mode: score VAL, average pose from the other episodes
        result['groups']['strip'] = json.loads(partial.read_text())['groups']['old']
        result['strip_episodes'] = eval_1223.P.VAL
    partial.write_text(json.dumps(result, indent=1))
    partial.rename(out_json)                              # the chain treats an existing OUT_JSON as done


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
