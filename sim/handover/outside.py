"""Bottle places OUTSIDE what the real demos covered, that the expert can still serve and the head camera sees.

  python sim/handover/outside.py --real RAW_DAY_DIR [RAW_DAY_DIR ...] --out places.json [--jobs 20]

1. Real places: the left grasp point of every demo (forward kinematics of the recorded joints) on the table.
2. Candidates: a grid over the tables, at least MARGIN_M outside the convex hull of the real places.
3. Kept: the bottle stands on a table, shows in the head picture at the start, and the scripted expert finishes the task
   there on every recording day of the look (two box poses each).
run.py --places places.json then draws each episode's bottle inside one of the kept cells.
"""
import argparse
import os
import json
import sys
from multiprocessing import get_context
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

CELL_M, MARGIN_M = 0.025, 0.025  # a place inside a kept cell stays at least MARGIN_M - CELL_M/2 outside
X_RANGE, Y_RANGE = (0.36, 0.96), (-0.06, 0.82)  # the tables within an arm's reach (assumed bounds of the search)
TABLE_EDGE_M = 0.035  # the bottle keeps this far from a table's edge
SEEN_PX, FRAME_MARGIN_PX = 300, 8  # bottle pixels the head picture shows; its middle and top this far inside


def distance_to_hull(point, polygon):
    """How far outside a counter-clockwise convex polygon a point lies (0 inside)."""
    import numpy as np

    from handover.sampling import inside

    if inside(point, polygon):
        return 0.0
    p, best = np.array(point, float), np.inf
    for a, b in zip(polygon, polygon[1:] + polygon[:1]):
        a, b = np.array(a, float), np.array(b, float)
        s = np.clip((p - a) @ (b - a) / max(float((b - a) @ (b - a)), 1e-12), 0, 1)
        best = min(best, float(np.linalg.norm(p - a - s * (b - a))))
    return best


def on_table(point, outlines):
    """True when a circle of TABLE_EDGE_M round the point lies on one of the table outlines."""
    import numpy as np

    from handover.sampling import hull, inside

    ring = [(point[0] + TABLE_EDGE_M * np.cos(a), point[1] + TABLE_EDGE_M * np.sin(a)) for a in np.arange(8) * np.pi / 4]
    return any(all(inside(p, hull(outline)) for p in [point, *ring]) for outline in outlines.values())


def real_places(folders):
    """(n, 2) bottle places of the demos: the left grasp point just after the hand closes."""
    import mujoco
    import numpy as np

    from handover import replay
    from handover.config import load_config
    from handover.world import build_model

    config = load_config(look="photo")
    model = build_model(config, config["task"]["bottle_positions"][0], config["box"]["nominal_pose"])
    data = mujoco.MjData(model)
    out = []
    for folder in folders:
        for episode in sorted(Path(folder).glob("ep_*")):
            demo = replay.Demo(episode)
            if demo.t_left_grasp is None:
                continue
            replay.set_robot(model, data, *demo.at(demo.t_left_grasp + 0.2))
            link = model.body("arm_l_link7").id
            out.append((data.xpos[link] + data.xmat[link].reshape(3, 3) @ config["task"]["grasp_point_link7"])[:2].copy())
    return np.array(out)


def day_configs():
    """The config of each recording day of the room look."""
    from handover.config import load_config

    config = load_config(look="room")
    out = []
    for day in config["days"]:
        today = {**config, "robot": {**config["robot"], **day.get("robot", {})}, "task": {**config["task"], **day.get("task", {})}}
        out.append(today)
    return out


def in_frame(model, data, config, cell):
    """True when the bottle's middle and top project into the head picture, FRAME_MARGIN_PX from its border."""
    import numpy as np

    camera = model.camera("head_cam").id
    width, height = config["cameras"]["head_cam"]["size"]
    focal = height / 2 / np.tan(np.radians(model.cam_fovy[camera]) / 2)
    tall = config["bottle"]["body_height_m"] + config["bottle"]["neck_height_m"] + config["bottle"]["cap_height_m"]
    for z in (tall / 2, tall):
        local = (np.array([*cell, config["table"]["height_m"] + z]) - data.cam_xpos[camera]) @ data.cam_xmat[camera].reshape(3, 3)
        u, v = width / 2 + focal * local[0] / -local[2], height / 2 - focal * local[1] / -local[2]
        if local[2] >= 0 or not (FRAME_MARGIN_PX <= u < width - FRAME_MARGIN_PX and FRAME_MARGIN_PX <= v < height - FRAME_MARGIN_PX):
            return False
    return True


def seen(cells):
    """Which cells show their bottle in the head picture at the start, on every day (segmentation render)."""
    import mujoco
    import numpy as np

    from handover.episode import Episode
    from handover.world import view_option

    keep = np.ones(len(cells), bool)
    for config in day_configs():
        episode = Episode(config, cells[0], config["box"]["nominal_pose"])
        model, data = episode.model, episode.data
        model.vis.quality.offsamples = 0
        ids = [g for g in range(model.ngeom) if model.body(model.geom_bodyid[g]).name == "pick_bottle"]
        adr = model.joint(model.body("pick_bottle").jntadr[0]).qposadr[0]
        width, height = config["cameras"]["head_cam"]["size"]
        with mujoco.Renderer(model, height=height, width=width) as renderer:
            renderer.enable_segmentation_rendering()
            for i, (x, y) in enumerate(cells):
                data.qpos[adr:adr + 2] = x, y
                mujoco.mj_forward(model, data)
                renderer.update_scene(data, camera="head_cam", scene_option=view_option("head_cam"))
                seg = renderer.render()
                rows, cols = np.nonzero(np.isin(seg[..., 0], ids) & (seg[..., 1] == int(mujoco.mjtObj.mjOBJ_GEOM)))
                keep[i] &= len(rows) >= SEEN_PX and in_frame(model, data, config, (x, y))
    return keep


def serve(job):
    """True when the expert finishes the task with the bottle at job's cell on job's day."""
    from handover import sampling
    from handover.episode import Episode

    cell, day, seed = job
    config = day_configs()[day]
    box = sampling.scene(config, seed)[1]
    return Episode(config, cell, box).run()["success"]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--real", nargs="+", required=True, help="folders of raw demos (only read)")
    parser.add_argument("--out", required=True)
    parser.add_argument("--jobs", type=int, default=20)
    args = parser.parse_args()
    for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):  # one thread a worker, they are many
        os.environ.setdefault(name, "1")
    from handover import gl

    gl.setup(True)
    import numpy as np

    from handover.sampling import hull

    real = real_places(args.real)
    polygon = hull([tuple(p) for p in real])
    outlines = day_configs()[0]["table"]["outlines"]
    grid = [[round(float(x), 3), round(float(y), 3)] for x in np.arange(*X_RANGE, CELL_M) for y in np.arange(*Y_RANGE, CELL_M)]
    outside = [c for c in grid if distance_to_hull(c, polygon) >= MARGIN_M and on_table(c, outlines)]
    visible = [c for c, ok in zip(outside, seen(outside)) if ok]
    days = len(day_configs())
    jobs = [(c, day, 1000 * i + 10 * day + trial) for i, c in enumerate(visible) for day in range(days) for trial in range(2)]
    with get_context("spawn").Pool(args.jobs) as pool:
        done = np.array(pool.map(serve, jobs)).reshape(len(visible), -1)
    per_day = done.reshape(len(visible), days, 2).any(axis=2)  # every day served at least once
    cells = [c for c, row, both in zip(visible, done, per_day) if both.all() and row.sum() >= 2 * days - 1]  # one miss in four allowed
    print("served of 4:", np.bincount(done.sum(1), minlength=2 * days + 1).tolist())
    stats = {"demos": len(real), "x": [float(real[:, 0].min()), float(real[:, 0].max())],
             "y": [float(real[:, 1].min()), float(real[:, 1].max())], "hull": [[round(float(v), 3) for v in p] for p in polygon]}
    new = np.array(cells)
    out = {"source": "outside.py: cells outside the real demos' bottle places that the expert served on every day",
           "real": stats, "cell_m": CELL_M, "margin_m": MARGIN_M, "cells": cells,
           "tried": [[*c, int(row.sum())] for c, row in zip(visible, done)], "hidden": [c for c in outside if c not in visible],
           "counts": {"outside_on_table": len(outside), "visible": len(visible), "served": len(cells)}}
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out))
    print("real", {k: v for k, v in stats.items() if k != "hull"})
    print("cells", out["counts"], "x", new[:, 0].min().round(3), new[:, 0].max().round(3), "y", new[:, 1].min().round(3),
          new[:, 1].max().round(3))


if __name__ == "__main__":
    main()
