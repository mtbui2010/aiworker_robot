"""Time one ask at a given thread count and number of noise draws."""
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
OUT = Path(__file__).resolve().parent
sys.path = [str(OUT.parent / 'causal')] + [p for p in sys.path if p != str(OUT)]

import numpy as np  # noqa: E402
import predict as P  # noqa: E402  (the causal study's module)
import torch  # noqa: E402

P.MODELS = dict(real='runs/smolvla_1223_s1')
policy, pre, post = P.load('real')
data = np.load(OUT / 't3.npz')
state = P.E['held0/state'][P.META['held0']['grasp'] - 49]
todo = [{c: data['held%d/none/%s' % (i, c)] for c in P.CAMS} for i in range(2)]
for threads in (2, 1):
    torch.set_num_threads(threads)
    for draws in (4, 1):
        P.DRAWS = draws
        noise = P.noise_for(policy)
        P.CACHE.clear()
        for label in ('cold', 'cached'):
            start = time.time()
            for images in todo:
                P.run(policy, pre, post, images, state, noise)
            print('threads %d draws %d %s: %.1f s per ask' % (threads, draws, label, (time.time() - start) / 2), flush=True)
