"""Records the far50 held-out episodes: places of the training region at least 4 cm from every place of the 50-place set.

usage: <sim python> gen_inside.py     (start detached; needs numpy only here)
Waits until the first generation of chain_simonly is DONE (both together would not leave enough RAM beside a training), then
runs gen_cpu.py with a places file of 5 mm cells. Stops on ../STOP.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
import numpy as np

FT = Path(__import__('os').path.expandvars('$FT_ROOT'))
PLAN = FT / 'sg2_1223/plan'
FIRST = FT / 'data_simonly_1226'
OUT = FT / 'data_simonly_1226_inside'
SIM_ROOM = __import__('os').path.expandvars('$WORK_ROOT/aiworker_robot_wt_sim-room')
DAY, FIFTY, SEED = '2026-12-18', 50, 1226  # as build_simonly.py
FAR_M, CELL_M, EPISODES = 0.04, 0.005, 32


def places():
    """Cells of the convex hull of the region's places whose every point is at least FAR_M from the 50 places."""
    sys.path.insert(0, SIM_ROOM + '/sim')
    from handover.sampling import hull, inside

    metas = []
    for folder, name in (('data_room2_1224', 'sg2_sim_bin_room2'), ('data_more_1224', 'sg2_sim_bin_more')):
        mapping = json.loads((FT / folder / 'lerobot' / name / 'meta/sim_episodes.json').read_text())
        metas += [json.loads((Path(mapping[str(i)]) / 'meta.json').read_text()) for i in range(len(mapping))]
    day = [i for i, m in enumerate(metas) if m.get('day') == DAY]
    fifty = np.array([metas[i]['bottle_xy'] for i in np.random.default_rng(SEED).permutation(day)[:FIFTY]])
    region = np.array([metas[i]['bottle_xy'] for i in day])
    polygon = hull(region.tolist())
    xs, ys = (np.arange(region[:, k].min(), region[:, k].max(), CELL_M) for k in (0, 1))
    clear = FAR_M + CELL_M * 0.75
    cells = [[round(float(x), 4), round(float(y), 4)] for x in xs for y in ys
             if inside((x, y), polygon) and np.linalg.norm(fifty - (x, y), axis=1).min() >= clear]
    print('%d cells of %.0f mm at least %.0f cm from the %d places' % (len(cells), CELL_M * 1000, FAR_M * 100, len(fifty)), flush=True)
    return dict(cells=cells, cell_m=CELL_M)


def main():
    while not (FIRST / 'DONE').exists():
        if (PLAN.parent / 'STOP').exists():
            sys.exit('STOP file present')
        time.sleep(60)
    if (OUT / 'DONE').exists():
        return
    OUT.mkdir(exist_ok=True)
    (OUT / 'places.json').write_text(json.dumps(places()))
    command = [sys.executable, str(PLAN / 'gen_cpu.py'), '--out', str(OUT), '--name', 'sg2_sim_bin_inside',
               '--count', str(EPISODES), '--seed', '70000', '--day', DAY, '--places', str(OUT / 'places.json'),
               '--lerobot', str(FT / 'lerobot05/bin/python'), '--teleop', __import__('os').path.expandvars('$WORK_ROOT/robot_teleop'),
               '--manifest', str(FT / 'data_v5/exports/sg2_bin_v5_green.json'),
               '--real', str(FT / 'data_1223/lerobot/sg2_bin_1223_green')]
    env = {**os.environ, 'CUDA_VISIBLE_DEVICES': '', 'PYTHONDONTWRITEBYTECODE': '1'}
    subprocess.run(command, check=True, env=env, cwd=SIM_ROOM)
    print('inside set done' if (OUT / 'DONE').exists() else 'inside set NOT done, see check.log', flush=True)


if __name__ == '__main__':
    main()
