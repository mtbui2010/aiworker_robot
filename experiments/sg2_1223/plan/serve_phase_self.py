"""Make the folder vlaserve loads for a phase-self checkpoint: links to its files plus action_decode.json.

usage: serve_phase_self.py CHECKPOINT_DIR(pretrained_model) OUT_DIR     (the checkpoint is not changed)
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import phase  # noqa: E402

checkpoint, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
record = json.loads((checkpoint / 'phase.json').read_text())
out.mkdir(parents=True, exist_ok=True)
for file in checkpoint.iterdir():
    link = out / file.name
    if not link.exists():
        link.symlink_to(file)
decode = dict(kind='flagged_relative', joint_dim=16, mean=record['mean'], std=record['std'],
              state_mask=[phase.mask(rep).tolist() for rep in range(len(phase.REPS))])
(out / 'action_decode.json').write_text(json.dumps(decode, indent=1))
print('[serve] %s -> %s' % (checkpoint, out))
