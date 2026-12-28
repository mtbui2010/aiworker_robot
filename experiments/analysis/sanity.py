"""Sanity checks before probing: the server answers the same for the same seed, and a replay of observation 0 matches the log."""
import sys
import time

import numpy as np

sys.path.insert(0, __import__('os').path.expandvars('$FT_ROOT/analysis'))
import probe_lib as P  # noqa: E402

RUN = sys.argv[1]
client = P.make_client()
df, n_obs = P.load_run(RUN)
print('run', RUN, 'rows', len(df), 'observations', n_obs)
frames, state = P.frames_of(RUN, 0), P.state_of(df, 0)
print('frame shapes', {k: v.shape for k, v in frames.items()})
t0 = time.time()
a = P.ask(client, frames, state, seed=0)
print('one call %.2f s, chunk shape %s' % (time.time() - t0, a.shape))
b = P.ask(client, frames, state, seed=0)
print('same seed twice, mean abs diff (arms, gl, gr):', P.chunk_distance(a, b))
c = P.ask(client, frames, state, seed=1)
print('seed 0 vs 1 (noise floor):', P.chunk_distance(a, c))
logged = P.target_rows(df, 0)
print('replay vs logged targets of the first chunk:', P.chunk_distance(a[:len(logged)], logged[:50]))
print('left gripper replay', np.round(a[::10, 7], 2), 'logged', np.round(logged[::10, 7], 2))
