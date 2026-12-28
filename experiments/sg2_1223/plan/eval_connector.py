"""../eval_1223.py for a checkpoint of train_connector.py, with the trained connector verified as loaded.

usage: eval_connector.py CHECKPOINT_DIR(pretrained_model) OUT_JSON
Fails if the file lacks the connector, if the policy does not hold exactly its values, or if they equal the frozen base.
"""
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

import torch  # noqa: E402

import connector  # noqa: E402
import eval_1223  # noqa: E402

# a run with the connector frozen: its connector is the pretrained one
FROZEN = os.path.join(os.path.dirname(HERE), 'runs/smolvla_1223_s1/checkpoints/008000/pretrained_model')

connector.install()
inner_load = eval_1223.P.load_policy


def load_verified(path):
    policy = inner_load(path)
    stored, base = connector.stored(path), connector.stored(FROZEN)
    held = {k: v.detach().cpu() for k, v in policy.state_dict().items() if k.startswith(connector.PREFIX)}
    assert stored and stored.keys() == held.keys() == base.keys(), 'connector keys differ: %d in file, %d in policy' % (
        len(stored), len(held))
    assert all(held[k].dtype == torch.float32 and torch.equal(held[k], stored[k].float()) for k in stored), \
        'connector weights were not loaded'
    change = sum((stored[k].float() - base[k].float()).norm().item() for k in stored)
    size = sum(base[k].float().norm().item() for k in base)
    assert change > 0, 'connector equals the frozen base: not trained'
    print('[connector] eval: %d tensors loaded, relative change from the base %.4f' % (len(held), change / size), flush=True)
    return policy


eval_1223.P.load_policy = load_verified

if __name__ == '__main__':
    eval_1223.main(sys.argv[1], sys.argv[2])
