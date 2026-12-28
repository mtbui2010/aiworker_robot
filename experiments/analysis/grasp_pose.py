"""How much does the arm pose at the moment of the grasp depend on the bottle position? (offline, reads the dataset only)

For every episode: the arm that moves (the gripper with the larger range), the grasp frame = the first frame where that gripper
closes past the middle of its range, the pose = that arm's 7 joints there. Then a straight-line fit of the pose on the bottle position
(bottle_map.json): R2 with leave-one-out over all 59 episodes, and the fit on the 51 train episodes scored on the 8 validation ones.
Writes analysis/out/grasp_pose.json (per episode: arm, grasp frame, pose) for later tests.
usage: grasp_pose.py
"""
import json
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

FT = Path(__import__('os').path.expandvars('$FT_ROOT'))
DATA = FT / 'data_v5/lerobot/sg2_bin_v5_green'
VAL = [3, 10, 17, 25, 32, 39, 46, 54]
ARM = {'l': (slice(0, 7), 7), 'r': (slice(8, 15), 15)}


def grasp_of(state):
    """(arm, frame, pose) of the first closing of the gripper that moves most."""
    # Both grippers move in every episode, so "the arm that moves most" is arbitrary; the owner says the LEFT arm grasps the bottle
    arm = 'l'
    joints, g = ARM[arm]
    middle = (state[:, g].min() + state[:, g].max()) / 2
    # closed = high value (about 1.0, open about 0.0-0.3); some episodes start closed, so take the first RISING crossing
    rising = np.nonzero((state[:-1, g] <= middle) & (state[1:, g] > middle))[0]
    frame = int(rising[0]) + 1
    # release = the first FALLING crossing after the grasp (the bottle is let go over the box)
    falling = np.nonzero((state[frame:-1, g] > middle) & (state[frame + 1:, g] <= middle))[0]
    release = int(falling[0]) + frame + 1 if len(falling) else None
    return arm, frame, state[frame, joints], release, (state[release, joints] if release is not None else None)


def r2(pred, true):
    return 1 - float(((pred - true) ** 2).sum() / ((true - true.mean(0)) ** 2).sum())


def main():
    table = pq.read_table(DATA / 'data/chunk-000/file-000.parquet', columns=['episode_index', 'frame_index', 'observation.state'])
    episode = table['episode_index'].to_numpy()
    state = np.array(table['observation.state'].to_pylist(), dtype=np.float64)
    bottle = {r['ep']: r['blob'][:2] for r in json.loads((FT / 'analysis/out/bottle_map.json').read_text())['rows']}
    rows = {}
    for ep in sorted(set(episode.tolist())):
        arm, frame, pose, release, release_pose = grasp_of(state[episode == ep])
        rows[ep] = dict(arm=arm, frame=frame, n=int((episode == ep).sum()), pose=pose.tolist(), bottle=bottle[ep],
                        release_frame=release, release_pose=None if release_pose is None else release_pose.tolist())
    arms = {a: sum(1 for r in rows.values() if r['arm'] == a) for a in ARM}
    print('episodes per arm', arms, '| grasp frame median %d of %d' % (
        np.median([r['frame'] for r in rows.values()]), np.median([r['n'] for r in rows.values()])))
    result = dict(arms=arms, episodes=rows)
    for arm in ARM:
        eps = [e for e in rows if rows[e]['arm'] == arm]
        if len(eps) < 8:
            continue
        x = np.c_[np.ones(len(eps)), [rows[e]['bottle'] for e in eps]]
        y = np.array([rows[e]['pose'] for e in eps])
        loo = np.array([x[i] @ np.linalg.lstsq(np.delete(x, i, 0), np.delete(y, i, 0), rcond=None)[0] for i in range(len(eps))])
        train = [i for i, e in enumerate(eps) if e not in VAL]
        val = [i for i, e in enumerate(eps) if e in VAL]
        coef = np.linalg.lstsq(x[train], y[train], rcond=None)[0]
        mean_err = np.abs(y[val] - y[train].mean(0)).mean()
        fit_err = np.abs(y[val] - x[val] @ coef).mean()
        result[arm] = dict(n=len(eps), r2_loo=r2(loo, y), r2_val=r2(x[val] @ coef, y[val]), mean_abs_err_average_pose=float(mean_err),
                           mean_abs_err_line_fit=float(fit_err))
        print('arm %s: n=%d  R2 leave-one-out %.2f | validation R2 %.2f | error rad: average pose %.3f, line on bottle %.3f' % (
            arm, len(eps), result[arm]['r2_loo'], result[arm]['r2_val'], mean_err, fit_err))
    (FT / 'analysis/out/grasp_pose.json').write_text(json.dumps(result, indent=1))


if __name__ == '__main__':
    main()
