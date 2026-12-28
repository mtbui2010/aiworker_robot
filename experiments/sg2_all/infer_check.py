"""One inference on a few frames of a dataset: chunk shape, range and error against the recorded action and against "hold still".

usage: infer_check.py CHECKPOINT_DIR(pretrained_model) DATASET_ROOT [PROMPT]      (offline, GPU, no robot)
"""
import sys

import numpy as np
from lerobot.datasets.lerobot_dataset import LeRobotDataset
from lerobot.policies.factory import make_pre_post_processors

sys.path.insert(0, __import__('os').path.expandvars('$FT_ROOT/analysis'))
import probe_ckpt as P  # noqa: E402


def main(path, root, prompt='bin the bottle'):
    P.PROMPT = prompt
    policy = P.load_policy(path)
    pre, post = make_pre_post_processors(policy.config, pretrained_path=path)
    data = LeRobotDataset('local/check', root=root, delta_timestamps={'action': [i / P.FPS for i in range(P.CHUNK)]})
    for idx in np.linspace(0, len(data) - P.CHUNK - 1, 4).astype(int):
        s = data[int(idx)]
        pred = P.chunk(policy, pre, post, s)
        rec = s['action'][:P.CHUNK, :16].numpy()
        hold = np.tile(s['observation.state'][:16].numpy(), (P.CHUNK, 1))
        print('frame %d: chunk %s range [%.2f, %.2f] | err vs recorded %.3f | hold-still vs recorded %.3f' % (
            idx, pred.shape, pred.min(), pred.max(), np.abs(pred - rec).mean(), np.abs(hold - rec).mean()), flush=True)


if __name__ == '__main__':
    main(*sys.argv[1:4])
