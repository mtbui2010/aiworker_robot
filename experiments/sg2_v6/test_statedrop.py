"""Check that train_statedrop.py hides the state about half of the time in training datasets and never in validation ones."""
import sys

import torch

sys.path.insert(0, __import__('os').path.expandvars('$FT_ROOT/sg2_v6'))
import train_statedrop  # noqa: E402,F401  (applies the patch)
from lerobot.datasets.lerobot_dataset import LeRobotDataset  # noqa: E402

ROOT = __import__('os').path.expandvars('$FT_ROOT/data_v5/lerobot/sg2_bin_v5_green')


def hidden_share(image_transforms, n=60):
    data = LeRobotDataset('local/sg2_bin_v5_green', root=ROOT, episodes=[0, 1], image_transforms=image_transforms)
    mean = torch.as_tensor(data.meta.stats['observation.state']['mean'])
    hits = sum(bool(torch.allclose(data[i * 7]['observation.state'].float(), mean.float())) for i in range(n))
    return hits / n


print('training-like dataset (image transforms set): hidden share %.2f' % hidden_share(lambda x: x))
print('validation-like dataset (no transforms): hidden share %.2f' % hidden_share(None))
