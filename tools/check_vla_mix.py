"""Offline checks of `vla_bin_mix` on the lab PC, from recorded demos. No robot, no server, CPU only.

    PYTHONPATH=../robot_body:../vlaserve CUDA_VISIBLE_DEVICES="" <ft>/lerobot05/bin/python tools/check_vla_mix.py phases
    ... HF_HOME=<ft>/hf HF_HUB_OFFLINE=1 ... tools/check_vla_mix.py policies [--fp32]

phases:   the skill's phase tracker against the training code (ft/sg2_1223/plan/phase.py), frame by frame, and its hand
          positions against the training FK (ft/analysis/fk_sg2.py).
policies: held-out demo moments asked through the skill's client, vlaserve's PolicyClient and vlaserve's app in this process
          (the two real checkpoints, loaded from the aliases); --fp32 keeps a float32 expert, as the relative one was trained.
"""
import argparse
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from aiworker_robot.skills import _vla_phase, vla_bin, vla_bin_mix  # noqa: E402

ARMS = {'left': slice(0, 7), 'right': slice(8, 15)}
AIM = {'grasp': 'left', 'handover': 'right'}  # the arm that aims in each relative phase


def training_code(ft):
    """The modules of the training run: (phase, trim_plan, fk_sg2)."""
    for folder in ('sg2_1223/plan', 'sg2_1223', 'analysis'):
        sys.path.append(str(ft / folder))
    import fk_sg2  # noqa: PLC0415
    import phase  # noqa: PLC0415
    import trim_plan  # noqa: PLC0415
    return phase, trim_plan, fk_sg2


def check_phases(ft):
    """True when the tracker and phase.py agree on every frame of every recorded episode."""
    phase, trim_plan, fk_sg2 = training_code(ft)
    thresholds = phase.gripper_thresholds()
    print('thresholds of phase.py %s, of the skill %s' % (thresholds, [_vla_phase.LEFT_CLOSED, _vla_phase.RIGHT_CLOSED]))
    wrong = frames = episodes = reached = 0
    fk_gap = 0.0
    for root in (phase.TRAIN, phase.HELD):
        for state, _ in trim_plan.load(root).values():
            tracker = _vla_phase.PhaseTracker()
            mine = [_vla_phase.NAMES.index(tracker.update(s)) for s in state]
            theirs = phase.phases(state, thresholds)
            wrong += int(np.sum(np.array(mine) != theirs))
            frames, episodes, reached = frames + len(state), episodes + 1, reached + (mine[-1] == 4)
            for side, part in (('l', ARMS['left']), ('r', ARMS['right'])):
                own = np.array([_vla_phase.hand_cm(side, s[part]) for s in state])
                trained = fk_sg2.tip_cm(side, state[:, part])
                # the two frames differ by a fixed offset only: compare the movement from the first frame
                fk_gap = max(fk_gap, float(np.abs((own - own[0]) - (trained - trained[0])).max()))
    print('%d episodes, %d frames: %d frames differ; %d episodes reach "after"; hand positions differ by at most %.2e cm'
          % (episodes, frames, wrong, reached, fk_gap))
    starts = [vla_bin.start_pose_problems(state[0]) for state, _ in trim_plan.load(phase.HELD).values()]
    print('start-pose check of vla_bin accepts the first state of %d of %d held-out episodes'
          % (sum(not p for p in starts), len(starts)))
    return wrong == 0 and fk_gap < 0.01


def in_process_client(aliases):
    """vlaserve's PolicyClient wired to vlaserve's own app and model manager in this process (CPU)."""
    from fastapi.testclient import TestClient  # noqa: PLC0415
    from vlaserve.client import PolicyClient  # noqa: PLC0415
    from vlaserve.server import ModelManager, create_app  # noqa: PLC0415

    client = PolicyClient('http://testserver', model=aliases[0])
    client._http = TestClient(create_app(ModelManager(default_device='cpu')))  # no socket is opened
    original = client._http.post
    client._http.post = lambda url, timeout=None, **kwargs: original(url, **kwargs)  # load() passes timeout=None
    return client


def moments(state):
    """[(phase, frame)]: the first frame of grasp and of handover, and one second later when still in that phase."""
    tracker = _vla_phase.PhaseTracker()
    names = [tracker.update(s) for s in state]
    out = []
    for name in AIM:
        if name in names:
            first = names.index(name)
            out += [(name, t) for t in (first, first + 15) if t < len(names) and names[t] == name]
    return out


def check_policies(ft, fp32, episodes):
    """Print, per phase and model, how far the answered joints are from the recorded actions."""
    import torch  # noqa: PLC0415
    from lerobot.datasets.lerobot_dataset import LeRobotDataset  # noqa: PLC0415

    phase, _, _ = training_code(ft)
    if fp32:
        import fp32rel  # noqa: PLC0415  (the training code's float32 expert, for every SmolVLA loaded from here on)
        fp32rel.install_fp32()
    torch.set_num_threads(4)  # a training run shares this machine
    data = LeRobotDataset('local/sg2_1223_heldout', root=str(phase.HELD))
    table = data.hf_dataset.with_format('numpy')
    episode_of = np.asarray(table['episode_index'])
    states, actions = np.stack(table['observation.state']), np.stack(table['action'])
    client = in_process_client([vla_bin_mix.ABSOLUTE_MODEL, vla_bin_mix.RELATIVE_MODEL])
    loaded = vla_bin_mix.PhaseClient(client, vla_bin_mix.ABSOLUTE_MODEL, vla_bin_mix.RELATIVE_MODEL, ('grasp', 'handover'))
    loaded.load()
    rows = {}
    for episode in episodes:
        frames = np.nonzero(episode_of == episode)[0]
        state, action = states[frames], actions[frames]
        for name, t in moments(state):
            item = data[int(frames[t])]
            images = {camera: (item['observation.images.' + camera].permute(1, 2, 0).numpy() * 255).round().astype(np.uint8)
                      for camera in ('head', 'wrist_l', 'wrist_r')}
            arm = ARMS[AIM[name]]
            for label, phases in (('absolute', ()), ('relative', ('grasp', 'handover'))):
                asker = vla_bin_mix.PhaseClient(client, vla_bin_mix.ABSOLUTE_MODEL, vla_bin_mix.RELATIVE_MODEL, phases)
                for past in state[:t]:
                    asker.watch(past)
                torch.manual_seed(0)
                chunk = asker.act(images=images, state=state[t], task=vla_bin.PROMPT)
                assert asker.chunks[-1][0] == name, 'the client took another phase'
                recorded = action[t:t + len(chunk.actions)]
                out = chunk.actions[:len(recorded)]
                side = AIM[name][0]
                hand = np.linalg.norm([_vla_phase.hand_cm(side, a[arm]) - _vla_phase.hand_cm(side, b[arm])
                                       for a, b in zip(out, recorded)], axis=1)
                rows.setdefault((name, label), []).append((
                    float(np.abs(out[:, arm] - recorded[:, arm]).mean()), float(hand.mean()),
                    float(np.abs(state[t][arm] - recorded[:, arm]).mean()),
                    float(np.abs(np.delete(out[0] - state[t], (7, 15))).max())))
            print('episode %d frame %d %s done' % (episode, t, name), flush=True)
    print('expert %s; mean over the chunk, aiming arm, against the recorded actions' % ('float32' if fp32 else 'as vlaserve loads it'))
    for (name, label), values in sorted(rows.items()):
        values = np.array(values)
        print('%-9s %-8s %2d moments: %.3f rad, hand %.1f cm (holding still %.3f rad); largest first-step gap %.2f rad (stop at %.1f)'
              % (name, label, len(values), values[:, 0].mean(), values[:, 1].mean(), values[:, 2].mean(), values[:, 3].max(),
                 vla_bin.CONFIG['max_jump']))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('what', choices=('phases', 'policies'))
    parser.add_argument('--ft', type=Path, default=Path('/media/cwroh-b/ws/ft'), help='the folder of the training runs and data')
    parser.add_argument('--episodes', default='0,3,6,9,11,13', help='held-out episodes asked by `policies`')
    parser.add_argument('--fp32', action='store_true', help='policies: keep the float32 expert of the relative checkpoint')
    args = parser.parse_args()
    if args.what == 'phases':
        return 0 if check_phases(args.ft) else 1
    check_policies(args.ft, args.fp32, [int(e) for e in args.episodes.split(',')])
    return 0


if __name__ == '__main__':
    sys.exit(main())
