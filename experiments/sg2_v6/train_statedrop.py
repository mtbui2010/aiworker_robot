"""lerobot-train with "state hiding": during training only, the joint state of a sample is replaced by the dataset mean with
probability STATE_DROP_P (default 0.5), so the policy must also learn to aim from the cameras. Validation and serving see the real state.

usage: python train_statedrop.py --config_path=...      (same arguments as lerobot-train; used by run_guarded.sh via TRAIN_CMD)
The training dataset is the only one built with image transforms (lerobot/datasets/factory.py), which is how it is told from the
validation dataset.
"""
import os

import torch
from lerobot.datasets.lerobot_dataset import LeRobotDataset
from lerobot.scripts.lerobot_train import main

P = float(os.environ.get('STATE_DROP_P', '0.5'))
STATE = 'observation.state'
_original_getitem = LeRobotDataset.__getitem__


def _getitem_with_hidden_state(self, idx):
    item = _original_getitem(self, idx)
    if self.image_transforms is not None and isinstance(item, dict) and STATE in item and torch.rand(1).item() < P:
        mean = torch.as_tensor(self.meta.stats[STATE]['mean'], dtype=item[STATE].dtype)
        item[STATE] = mean.reshape(item[STATE].shape)       # the mean state: "no information" after normalisation
    return item


LeRobotDataset.__getitem__ = _getitem_with_hidden_state

if __name__ == '__main__':
    print('state hiding on: probability %.2f' % P, flush=True)
    main()
