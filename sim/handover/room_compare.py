"""Real frames beside the "photo" and the "room" look at the same recorded joints, with two numbers for each look.

  python sim/handover/room_compare.py [--gpu] [--out sim/out/handover/room]
         [--episodes ep_0028 ep_0031 ep_0033] [--root OTHER_DAY_DIR] [--name compare.jpg]

Instants: start, grasp, hand-over, drop (from the gripper signals). Numbers, over background pixels only (the robot, the
bottle and the box are masked out by the render):
  similarity  mean structural similarity of the grey pictures (1 = identical)
  colour      mean absolute difference per channel, grey levels
  edges       median distance (px, capped) from a sim image edge to the nearest real edge
  matches     SIFT matches between real and sim that land within 6 px of each other
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from handover import gl  # noqa: E402

CAMERA_OF = {"head": "head_cam", "wrist_l": "wrist_l_cam", "wrist_r": "wrist_r_cam"}
MOMENTS = ("start", "grasp", "handover", "drop")
CLOSED_RAD = 0.45
EDGE_CAP_PX, NEAR_PX = 10.0, 6.0


def moments(demo):
    """{name: seconds}: the start, the left grasp, the right hand closing on it, the right hand letting go."""
    import numpy as np

    left, right = demo.state[:, 7] > CLOSED_RAD, demo.state[:, 15] > CLOSED_RAD
    closes = lambda s: demo.t[np.flatnonzero(~s[:-1] & s[1:])]  # noqa: E731
    opens = lambda s: demo.t[np.flatnonzero(s[:-1] & ~s[1:])]  # noqa: E731
    grasp = float(closes(left)[0])
    handover = float(next(t for t in closes(right) if t > grasp))
    drop = float(next((t for t in opens(right) if t > handover), demo.t[-1]))
    return {"start": 0.0, "grasp": grasp + 0.6, "handover": handover + 0.4, "drop": drop - 0.2}


def bottle_at(replay, model, data, demo, t, grasp, table_z, times):
    """The bottle's (position, rotation) at t, carried by the right hand after it closed."""
    handover = times["handover"] - 0.4
    if t <= handover:
        return replay.bottle_pose(model, data, demo, t, grasp, table_z)
    position, rotation = replay.bottle_pose(model, data, demo, handover, grasp, table_z)
    body = model.body("arm_r_link7").id
    replay.set_robot(model, data, *demo.at(handover))
    at, turn = data.xpos[body].copy(), data.xmat[body].reshape(3, 3).copy()
    replay.set_robot(model, data, *demo.at(t))
    now, rot = data.xpos[body], data.xmat[body].reshape(3, 3)
    return now + rot @ turn.T @ (position - at), rot @ turn.T @ rotation


def foreground(renderer, model, data, camera, view_option):
    """Pixels the robot, the bottle or the box cover in a sim picture, grown a little."""
    import cv2
    import mujoco
    import numpy as np

    renderer.enable_segmentation_rendering()
    renderer.update_scene(data, camera=camera, scene_option=view_option(camera))
    seg = renderer.render()
    renderer.disable_segmentation_rendering()
    names = [(model.geom(g).name, model.body(model.geom_bodyid[g]).name) for g in range(model.ngeom)]
    moving = [g for g, pair in enumerate(names) if any(n.startswith(("arm_", "gripper_", "head_", "pad_", "pick_bottle", "box"))
                                                       for n in pair)]
    mask = np.isin(seg[..., 0], moving) & (seg[..., 1] == int(mujoco.mjtObj.mjOBJ_GEOM))
    return cv2.dilate(mask.astype(np.uint8), np.ones((15, 15), np.uint8)) > 0


def similarity(cv2, np, a, b, keep):
    """Mean structural similarity of two grey pictures over the kept pixels."""
    a, b = a.astype(np.float32), b.astype(np.float32)
    blur = lambda x: cv2.GaussianBlur(x, (11, 11), 1.5)  # noqa: E731
    ma, mb = blur(a), blur(b)
    va, vb, cov = blur(a * a) - ma * ma, blur(b * b) - mb * mb, blur(a * b) - ma * mb
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    score = (2 * ma * mb + c1) * (2 * cov + c2) / ((ma * ma + mb * mb + c1) * (va + vb + c2))
    return float(score[keep].mean())


def numbers(cv2, np, real, sim, hidden):
    """The four measures of one pair of pictures over pixels outside `hidden`."""
    keep = ~hidden
    ga, gb = cv2.cvtColor(real, cv2.COLOR_BGR2GRAY), cv2.cvtColor(sim, cv2.COLOR_BGR2GRAY)
    edge_real, edge_sim = cv2.Canny(cv2.GaussianBlur(ga, (0, 0), 1), 30, 80), cv2.Canny(cv2.GaussianBlur(gb, (0, 0), 1), 30, 80)
    to_real = cv2.distanceTransform((edge_real == 0).astype(np.uint8), cv2.DIST_L2, 3)
    on = (edge_sim > 0) & keep
    sift = cv2.SIFT_create(contrastThreshold=0.01)
    mask = keep.astype(np.uint8) * 255
    (ka, da), (kb, db) = sift.detectAndCompute(ga, mask), sift.detectAndCompute(gb, mask)
    near = 0
    if da is not None and db is not None:
        for m in cv2.BFMatcher(cv2.NORM_L2, crossCheck=True).match(da, db):
            near += np.linalg.norm(np.subtract(ka[m.queryIdx].pt, kb[m.trainIdx].pt)) < NEAR_PX
    return {"similarity": similarity(cv2, np, ga, gb, keep),
            "colour": float(np.abs(real.astype(np.float32) - sim)[keep].mean()),
            "edges": float(np.median(np.minimum(to_real[on], EDGE_CAP_PX))) if on.any() else EDGE_CAP_PX,
            "matches": int(near)}


def look_of(look, episode, times, root, tables):
    """{(moment, camera): (sim picture, foreground mask)} of one look for one demo."""
    import cv2
    import mujoco
    import numpy as np

    from handover import replay, textures
    from handover.config import load_config
    from handover.realism import ImagePipeline
    from handover.record import Cameras
    from handover.world import BOTTLE, build_model, quat_of, view_option

    config = load_config(look=look)
    if look not in tables:
        tables[look] = textures.build(config)
    found, gains = tables[look]
    demo = replay.Demo(root / episode)
    box = config["box"]["calibration_poses"].get(episode, config["box"]["nominal_pose"])
    table_z = config["table"]["height_m"]
    model = build_model(config, config["task"]["bottle_positions"][0], box, found)
    data = mujoco.MjData(model)
    cameras = Cameras(model, config)
    grasp = np.array(config["task"]["grasp_point_link7"])
    out = {}
    for moment, t in times.items():
        position, rotation = bottle_at(replay, model, data, demo, t, grasp, table_z, times)
        replay.pose_scene(model, data, demo, min(t, demo.t_left_grasp), config, box, table_z)
        replay.set_robot(model, data, *demo.at(t))
        adr = model.joint(model.body(BOTTLE).jntadr[0]).qposadr[0]
        data.qpos[adr:adr + 3], data.qpos[adr + 3:adr + 7] = position, quat_of(rotation)
        mujoco.mj_forward(model, data)
        for stream, camera in CAMERA_OF.items():
            pipe = ImagePipeline(config["look"][camera], (gains or {}).get(camera), {}, camera, 0)
            picture = cv2.cvtColor(pipe(cameras.render(data, camera)), cv2.COLOR_RGB2BGR)
            renderer = cameras.renderers[cameras.sizes[camera]]
            out[moment, stream] = (picture, foreground(renderer, model, data, camera, view_option))
    cameras.close()
    return out


def sheet(cv2, np, rows):
    """Rows of (title, {camera: [real, photo, room]}): head on the left, both wrists upright on the right."""
    out = []
    for title, cells in rows:
        lines = []
        for k, label in enumerate(("real", "old (photo)", "new (room)")):
            head = cv2.resize(cells["head"][k], (756, 424))
            wrists = [cv2.rotate(cells[c][k], cv2.ROTATE_90_COUNTERCLOCKWISE) for c in ("wrist_l", "wrist_r")]
            line = np.hstack([head, *wrists])
            cv2.rectangle(line, (0, 0), (430, 22), (0, 0, 0), -1)
            cv2.putText(line, f"{label}  {title}", (6, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
            lines += [line, np.full((3, line.shape[1], 3), 255, np.uint8)]
        out += [*lines, np.full((14, lines[0].shape[1], 3), 90, np.uint8)]
    return np.vstack(out)


def wrist_sheet(cv2, np, rows):
    """The wrist pictures alone and larger: a column per instant and wrist, real over old over new."""
    columns = []
    for title, cells in rows:
        for stream in ("wrist_l", "wrist_r"):
            stack = []
            for k, label in enumerate(("real", "old", "new")):
                picture = cv2.resize(cv2.rotate(cells[stream][k], cv2.ROTATE_90_COUNTERCLOCKWISE), (360, 636),
                                     interpolation=cv2.INTER_CUBIC)
                cv2.rectangle(picture, (0, 0), (360, 20), (0, 0, 0), -1)
                cv2.putText(picture, f"{label} {stream} {title}", (4, 14), cv2.FONT_HERSHEY_SIMPLEX, 0.36, (255, 255, 255), 1,
                            cv2.LINE_AA)
                stack += [picture, np.full((4, 360, 3), 255, np.uint8)]
            columns += [np.vstack(stack), np.full((len(np.vstack(stack)), 6, 3), 90, np.uint8)]
    half = len(columns) // 2
    return np.vstack([np.hstack(columns[:half]), np.full((14, np.hstack(columns[:half]).shape[1], 3), 90, np.uint8),
                      np.hstack(columns[half:])])


def compare(episodes, out, root=None, name="compare.jpg", gpu=False, shown=None, wrists=None):
    gl.setup(gpu)
    import cv2
    import numpy as np

    from handover import replay
    from handover.config import data_dir, load_config

    base = load_config()
    root = Path(root) if root else data_dir(base)
    if root is None or not root.is_dir():
        raise SystemExit("the real demos are not on this machine (config data.dir / HANDOVER_REAL_DATA)")
    tables, scores, rows = {}, [], []
    for index, episode in enumerate(episodes):
        demo = replay.Demo(root / episode)
        times = moments(demo)
        looks = {look: look_of(look, episode, times, root, tables) for look in ("photo", "room")}
        for moment, t in times.items():
            cells = {}
            for stream in CAMERA_OF:
                real = cv2.imread(str(demo.frame_path(stream, t)))
                hidden = looks["photo"][moment, stream][1] | looks["room"][moment, stream][1]  # the same pixels for both
                cells[stream] = [real]
                for look, pictures in looks.items():
                    picture = pictures[moment, stream][0]
                    cells[stream].append(picture)
                    scores.append({"look": look, "episode": episode, "moment": moment, "camera": stream,
                                   **numbers(cv2, np, real, picture, hidden)})
            if shown is None or (index, moment) in shown:
                rows.append((f"{episode} {moment} t={t:.1f}s", cells))
    out.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out / name), sheet(cv2, np, rows), [cv2.IMWRITE_JPEG_QUALITY, 88])
    if wrists:
        cv2.imwrite(str(out / wrists), wrist_sheet(cv2, np, rows), [cv2.IMWRITE_JPEG_QUALITY, 88])
    summary = summarise(scores)
    (out / name).with_suffix(".json").write_text(json.dumps({"summary": summary, "pairs": scores}, indent=1))
    for camera, per_look in summary.items():
        for look, values in per_look.items():
            print(camera, look, " ".join(f"{k} {v:.3f}" for k, v in values.items()))


def summarise(scores):
    """{camera or "all": {look: {measure: mean}}}."""
    out = {}
    for camera in [*CAMERA_OF, "all"]:
        for look in ("photo", "room"):
            chosen = [s for s in scores if s["look"] == look and camera in (s["camera"], "all")]
            out.setdefault(camera, {})[look] = {k: sum(s[k] for s in chosen) / len(chosen)
                                                for k in ("similarity", "colour", "edges", "matches")}
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--episodes", nargs="+", default=["ep_0028", "ep_0031", "ep_0033"])
    parser.add_argument("--root", help="another day's demo folder (default: config data.dir)")
    parser.add_argument("--name", default="compare.jpg")
    parser.add_argument("--wrists", help="also write the wrist pictures alone, larger, under this name")
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parents[1] / "out/handover/room")
    parser.add_argument("--gpu", action="store_true")
    parser.add_argument("--rows", nargs="*", help="rows of the sheet as INDEX:MOMENT (default: all)")
    args = parser.parse_args()
    shown = {(int(r.split(":")[0]), r.split(":")[1]) for r in args.rows} if args.rows else None
    compare(args.episodes, args.out, args.root, args.name, args.gpu, shown, args.wrists)


if __name__ == "__main__":
    main()
