"""Quick facts: are the two sim sets the same motion, are SmolVLA frozen weights identical across runs."""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, __import__('os').path.expandvars('$FT_ROOT/sg2_1223'))
import numpy as np
from safetensors import safe_open

import trim_plan as T

FT = Path(__import__('os').path.expandvars('$FT_ROOT'))
a = T.load(FT / 'data_sim_1223/lerobot/sg2_sim_bin_1223')
b = T.load(FT / 'data_room_1224/lerobot/sg2_sim_bin_room')
same = [a[e][1].shape == b[e][1].shape for e in a]
diff = [np.abs(a[e][1] - b[e][1]).max() for e, s in zip(a, same) if s]
print('old vs room sim: same length %d/%d, max action diff %.4f' % (sum(same), len(same), max(diff) if diff else -1))


def weights(run):
    return safe_open(FT / 'sg2_1223/runs' / run / 'checkpoints/008000/pretrained_model/model.safetensors', framework='pt')


ref, other = weights('smolvla_1223_s1'), weights('smolvla_room_s1')
groups = {}
for k in ref.keys():
    top = 'vision' if 'vision_model' in k else 'connector' if 'connector' in k else 'vlm_text' if '.vlm.' in k else 'expert/proj'
    changed = not (ref.get_tensor(k) == other.get_tensor(k)).all().item()
    total, n = groups.get(top, (0, 0))
    groups[top] = (total + 1, n + int(changed))
print('tensors (total, differing) real_s1 vs room_s1:', groups)
