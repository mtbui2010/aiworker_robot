"""Stamp the commands of a COPY of raw episodes earlier, so that they lead the measured joints as much as in the demos.

usage: shift_commands.py DATASET_COPY SECONDS      (run once; an episode already shifted is refused)
The action of the training export at time t then is the command that was sent at t + SECONDS.
"""
import json
import os
import sys
from pathlib import Path

import numpy as np

STREAMS = ('action_leader_l_t', 'action_leader_r_t')

copy, seconds = Path(sys.argv[1]), float(sys.argv[2])
episodes = sorted(copy.glob('raw/*/ep_*'))
assert episodes, 'no episodes under %s' % copy
metas = {episode: json.loads((episode / 'meta.json').read_text()) for episode in episodes}
done = [episode.name for episode, meta in metas.items() if 'command_shift_s' in meta]
assert not done, 'already shifted: %s' % done[:3]

for episode, meta in metas.items():
    arrays = dict(np.load(episode / 'streams.npz'))
    for name in STREAMS:
        arrays[name] = arrays[name] - seconds
    # write next to the file and replace it, so a hard-linked original is never changed
    temporary = episode / 'streams.tmp.npz'
    np.savez(temporary, **arrays)
    os.replace(temporary, episode / 'streams.npz')
    meta['command_shift_s'] = seconds
    (episode / 'meta.json').write_text(json.dumps(meta, indent=1))
print('[shift] %d episodes, commands %.2f s earlier' % (len(episodes), seconds))
