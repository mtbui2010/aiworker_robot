"""A: is the early approach learned? R and E0 (seeds 1, 2) asked 1..5 s after the start, on training and held-out episodes.

The chunk asked at frame f is compared with the recorded command at frames f..f+49. writes preds_early.npz.
On the GPU (CAUSAL_DEVICE=cuda) it stays under 3.5 GB and stops as soon as the chain trains anything but ACT.
"""
import subprocess

import numpy as np
import predict as P
import torch

HERE = P.HERE
SECONDS = (1, 2, 3, 4, 5)
MODELS = dict(real_s1='runs/smolvla_1223_s1', real_s2='runs/smolvla_1223_s2',
              e0_s1='plan/runs/smolvla_e0_base_s1', e0_s2='plan/runs/smolvla_e0_base_s2')


def gpu_is_free():
    """False when the training on the GPU may need the room."""
    used = int(subprocess.check_output(['nvidia-smi', '--query-gpu=memory.used', '--format=csv,noheader,nounits']).split()[0])
    big = subprocess.run(['pgrep', '-f', 'train_lora.py|pi05[a-z_0-9]*.json'], capture_output=True).returncode == 0
    return not big and used < 16000


def main():
    P.MODELS = MODELS
    if P.DEVICE == 'cuda':
        assert gpu_is_free(), 'the GPU is wanted by training'
        torch.cuda.set_per_process_memory_fraction(3.2e9 / torch.cuda.get_device_properties(0).total_memory)
    frames = {s: P.K.Frames(s) for s in ('train', 'held')}
    samples = {}
    for name, m in P.META.items():
        state = P.E[name + '/state']
        for t in SECONDS:
            if 15 * t >= len(state):
                continue
            s = frames[m['split']](m['ep'], 15 * t)
            images = {c: (s['observation.images.' + c] * 255).round().byte().permute(1, 2, 0).numpy() for c in P.CAMS}
            samples['%s/%d' % (name, t)] = (images, state[15 * t])
    print(len(samples), 'samples', flush=True)
    path = HERE / 'preds_early.npz'
    out = dict(np.load(path)) if path.exists() else {}
    for model in MODELS:
        policy, pre, post = P.load(model)
        noise = P.noise_for(policy)
        for i, (key, (images, state)) in enumerate(samples.items()):
            if model + '|' + key in out:
                continue
            if i % 20 == 0:
                if P.DEVICE == 'cuda' and not gpu_is_free():
                    np.savez(path, **out)
                    raise SystemExit('stopped: training wants the GPU')
                print(model, i, flush=True)
            out[model + '|' + key] = P.run(policy, pre, post, images, state, noise).mean(0).astype(np.float32)
        np.savez(path, **out)
        if P.DEVICE == 'cuda':
            print(model, 'peak GPU %.2f GB' % (torch.cuda.max_memory_reserved() / 1e9), flush=True)
        del policy
        P.CACHE.clear()


if __name__ == '__main__':
    main()
