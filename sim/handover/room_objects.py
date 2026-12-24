"""Measure the bottle and the box from the demos, one fit per episode, so their spread is the uncertainty.

  python sim/handover/room_objects.py [--gpu] [--episodes ep_0001 ...]     (writes sim/out/handover/room/objects.json)

Bottle: a standing cylinder fitted to the outline of its green sleeve in the frames of the left wrist
on the way to the grasp, then the cap to its brown outline. Box: the twelve edges of a cuboid fitted to image
edges of the same direction, from the start poses of calibrate.py. Cross-check of the diameter: the finger gap the
forward kinematics gives at the gripper angle that holds the bottle. Cameras: the refined mounts of the "room" scene.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from handover import gl  # noqa: E402

RING = 48  # points per circle of the cylinder model
DIRECTIONS = 24  # support directions of an outline
EDGE_BINS, EDGE_REACH_PX = 6, 8.0  # edge directions told apart; farther than this an edge counts as not found
BOX_EPISODES = ("ep_0001", "ep_0003", "ep_0009", "ep_0016")  # the episodes with a known start pose (config box)


def _rings(np, x, y, radius, z0, z1):
    angle = np.linspace(0, 2 * np.pi, RING, endpoint=False)
    circle = np.c_[x + radius * np.cos(angle), y + radius * np.sin(angle)]
    return np.vstack([np.c_[circle, np.full(RING, z)] for z in (z0, z1)])


def _support(np, pixels):
    """Largest extent of a point set in each direction (its convex outline, direction by direction)."""
    angle = np.linspace(0, 2 * np.pi, DIRECTIONS, endpoint=False)
    return (pixels @ np.stack([np.cos(angle), np.sin(angle)])).max(0)


def _blob(cv2, np, mask):
    """Contour points of the largest blob, or None when it is small or cut by the frame."""
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8))
    if count < 2:
        return None
    k = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    x, y, w, h, area = stats[k]
    if area < 300 or x <= 1 or y <= 1 or x + w >= mask.shape[1] - 1 or y + h >= mask.shape[0] - 1:
        return None
    contours, _ = cv2.findContours((labels == k).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    return contours[0][:, 0].astype(float)


def _green(cv2, np, image):
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, (65, 110, 25), (100, 255, 255))
    return cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))


def bottle_views(rig, demo, episode, config):
    """[(view, green outline)] of the standing bottle before the grasp, the robot not in front of it."""
    import cv2
    import numpy as np

    from handover import room_views

    out = []
    until = demo.t_left_grasp - 1.2
    for camera, times in (("wrist_l_cam", np.arange(0.0, until, 0.4)),):  # one camera: the head disagrees by 2-3 cm
        for t in times:
            stream = room_views.STREAM[camera]
            t = float(demo.frame_t[stream][int(np.argmin(np.abs(demo.frame_t[stream] - t)))])
            if camera != "head_cam" and room_views.joint_speed(demo, t) > 0.04:
                continue
            path = demo.frame_path(stream, t)
            outline = _blob(cv2, np, _green(cv2, np, cv2.imread(str(path))))
            if outline is None:
                continue
            robot = rig.robot_mask(demo, t, camera)
            u, v = outline.astype(int).T
            if robot[v, u].mean() > 0.02:  # an arm or a finger in front changes the outline
                continue
            pos, rot = rig.pose(demo, t, camera)
            cam = config["cameras"][camera]
            out.append((room_views.View(camera, episode, 0, t, pos, rot, cam["focal_px"], cam["size"], path=path), outline))
    return out


def _upright_directions(np, view, x, y, table_z):
    """Which support directions do not point down the bottle: the glossy table mirrors its green below the bottom."""
    foot = view.project(np.array([[x, y, table_z + 0.1], [x, y, table_z]]))[0]
    down = (foot[1] - foot[0]) / np.linalg.norm(foot[1] - foot[0])
    angle = np.linspace(0, 2 * np.pi, DIRECTIONS, endpoint=False)
    return np.cos(angle) * down[0] + np.sin(angle) * down[1] < 0.75


def fit_bottle(views, start_xy, table_z):
    """Least squares of position, sleeve radius and sleeve top to the outlines of a bottle standing on the table:
    (x, y, radius, height), rms px."""
    import numpy as np
    from scipy.optimize import least_squares

    seen = [(view, _support(np, outline), _upright_directions(np, view, *start_xy, table_z)) for view, outline in views]

    def residuals(p):
        x, y, radius, height = p
        rings = _rings(np, x, y, radius, table_z, table_z + height)
        return np.concatenate([(_support(np, view.project(rings)[0]) - s)[use] / 2 for view, s, use in seen])

    start = np.r_[start_xy, 0.022, 0.13]
    sol = least_squares(residuals, start, loss="soft_l1", f_scale=1.0, x_scale=[0.02, 0.02, 0.003, 0.02])
    return sol.x, float(np.sqrt(np.mean((2 * residuals(sol.x)) ** 2)))


def cap_outline(cv2, np, view, xy, radius, sleeve_top, table_z):
    """Outline of the cap: GrabCut seeded with where a cap on this bottle can show (its brown is near the wood's)."""
    def hull(r, z0, z1):
        pixels = view.project(_rings(np, *xy, r, table_z + z0, table_z + z1))[0]
        out = np.zeros(view.size[::-1], np.uint8)
        cv2.fillConvexPoly(out, cv2.convexHull(pixels.astype(np.int32)), 1)
        return out > 0

    mask = np.full(view.size[::-1], cv2.GC_BGD, np.uint8)
    mask[cv2.dilate(hull(radius * 1.6, sleeve_top, sleeve_top + 0.065).astype(np.uint8), np.ones((9, 9), np.uint8)) > 0] = cv2.GC_PR_BGD
    mask[hull(radius * 0.95, sleeve_top + 0.010, sleeve_top + 0.040)] = cv2.GC_PR_FGD
    mask[hull(radius * 0.45, sleeve_top + 0.016, sleeve_top + 0.028)] = cv2.GC_FGD
    if (mask == cv2.GC_FGD).sum() < 20:
        return None
    cv2.setRNGSeed(0)
    background, foreground = np.zeros((1, 65)), np.zeros((1, 65))
    cv2.grabCut(view.image, mask, None, background, foreground, 6, cv2.GC_INIT_WITH_MASK)
    cap = ((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD)) & hull(radius * 1.6, sleeve_top + 0.006, sleeve_top + 0.065)
    cap = cv2.morphologyEx(cap.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    return _blob(cv2, np, cap)


def fit_cap(views, xy, radius, sleeve_top, table_z):
    """(cap radius, cap bottom, cap top above the table), rms px, number of views."""
    import cv2
    import numpy as np
    from scipy.optimize import least_squares

    seen = []
    for view, _ in views:
        if view.camera == "head_cam":
            continue  # the head sees the cap against wood of nearly the same hue
        outline = cap_outline(cv2, np, view, xy, radius, sleeve_top, table_z)
        if outline is not None:
            seen.append((view, _support(np, outline)))
    if len(seen) < 3:
        return None

    def residuals(p):
        r, z0, z1 = p
        return np.ravel([(_support(np, v.project(_rings(np, *xy, r, table_z + z0, table_z + z1))[0]) - s) / 2 for v, s in seen])

    sol = least_squares(residuals, [0.019, sleeve_top + 0.012, sleeve_top + 0.032], loss="soft_l1", x_scale=[0.003, 0.005, 0.005])
    return sol.x, float(np.sqrt(np.mean((2 * residuals(sol.x)) ** 2))), len(seen)


def finger_gap(rig, demo):
    """Distance between the pad faces of the left hand at the gripper angle that holds the bottle."""
    import numpy as np

    from handover import replay

    t = demo.t_left_grasp + 2.0
    state, body = demo.at(t)
    replay.set_robot(rig.model, rig.data, state, body)
    pads = [rig.data.geom(f"pad_gripper_l_{f}").xpos.copy() for f in ("r2", "l2")]
    axis = rig.data.geom("pad_gripper_l_r2").xmat.reshape(3, 3)[:, 1]
    thickness = 2 * rig.model.geom("pad_gripper_l_r2").size[1]
    return float(abs(np.dot(pads[0] - pads[1], axis)) - thickness), float(state[7])


def box_edges(size, pose, table_z):
    """The twelve edges of the box as (start, end, the outward normals of the two faces that meet there)."""
    import numpy as np

    length, width, height = size
    x, y, yaw = pose
    turn = np.array([[np.cos(yaw), -np.sin(yaw), 0], [np.sin(yaw), np.cos(yaw), 0], [0, 0, 1]])
    corner = lambda i, j, k: turn @ [i * length / 2, j * width / 2, k * height] + [x, y, table_z]
    edges = []
    for axis in range(3):
        others = [a for a in range(3) if a != axis]
        for s0 in (0, 1):
            for s1 in (0, 1):
                ends, normals = [], []
                for s in (0, 1):
                    bits = [0, 0, 0]
                    bits[axis], bits[others[0]], bits[others[1]] = s, s0, s1
                    ends.append(corner(2 * bits[0] - 1, 2 * bits[1] - 1, bits[2]))
                for other, bit in zip(others, (s0, s1)):
                    local = np.zeros(3)
                    local[other] = 2 * bit - 1
                    normals.append(turn @ local)
                edges.append((ends[0], ends[1], normals))
    return edges


def edge_maps(cv2, np, image, mask):
    """Distance to the nearest image edge of each direction bin."""
    grey = cv2.GaussianBlur(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY), (0, 0), 0.8)
    edges = cv2.Canny(grey, 30, 80) > 0
    edges &= ~mask
    gx, gy = cv2.Sobel(grey, cv2.CV_32F, 1, 0), cv2.Sobel(grey, cv2.CV_32F, 0, 1)
    along = (np.arctan2(gy, gx) + np.pi / 2) % np.pi  # direction of the edge itself
    maps = []
    for k in range(EDGE_BINS):
        centre = (k + 0.5) * np.pi / EDGE_BINS
        near = np.abs((along - centre + np.pi / 2) % np.pi - np.pi / 2) < np.pi / EDGE_BINS
        maps.append(np.minimum(cv2.distanceTransform((~(edges & near)).astype(np.uint8), cv2.DIST_L2, 3), EDGE_REACH_PX))
    return np.stack(maps).astype(np.float32)


def box_views(rig, demo, episode, config):
    """[(view, edge maps)] of the start of the episode (the box stands still until the bottle drops into it)."""
    import cv2
    import numpy as np

    from handover import room_views

    out, taken = [], []
    for camera, times in (("head_cam", [0.0]), ("wrist_r_cam", np.arange(0.0, 16.0, 0.5)), ("wrist_l_cam", [0.0])):
        for t in times:
            stream = room_views.STREAM[camera]
            t = float(demo.frame_t[stream][int(np.argmin(np.abs(demo.frame_t[stream] - t)))])
            if camera != "head_cam" and room_views.joint_speed(demo, t) > 0.03:
                continue
            pos, rot = rig.pose(demo, t, camera)
            if any(c == camera and np.linalg.norm(pos - p) < 0.04 and rot[:, 2] @ r[:, 2] > 0.995 for c, p, r in taken):
                continue
            taken.append((camera, pos, rot))
            path = demo.frame_path(stream, t)
            cam = config["cameras"][camera]
            view = room_views.View(camera, episode, 0, t, pos, rot, cam["focal_px"], cam["size"], path=path)
            out.append((view, edge_maps(cv2, np, cv2.imread(str(path)), rig.robot_mask(demo, t, camera))))
    return out


def fit_box(views, start_pose, start_size, table_z):
    """Fit (x, y, yaw, length, width, height) to the image edges: parameters, mean edge distance px."""
    import numpy as np
    from scipy.ndimage import map_coordinates
    from scipy.optimize import least_squares

    along = np.linspace(0.04, 0.96, 24)

    def residuals(p):
        out = []
        for view, maps in views:
            for a, b, normals in box_edges(p[3:6], p[:3], table_z):
                points = a + along[:, None] * (b - a)
                pixels, depth = view.project(points)
                width, height = view.size
                inside = (depth > 0.05) & (pixels[:, 0] > 0) & (pixels[:, 0] < width - 1) & (pixels[:, 1] > 0) & (pixels[:, 1] < height - 1)
                facing = any(n @ (view.pos - a) > 0 for n in normals)
                direction = np.gradient(pixels, axis=0)
                angle = np.arctan2(direction[:, 1], direction[:, 0]) % np.pi
                # interpolate between direction bins as well as between pixels
                bins = angle / np.pi * EDGE_BINS - 0.5
                value = map_coordinates(maps, [bins % EDGE_BINS, pixels[:, 1], pixels[:, 0]], order=1, mode="grid-wrap")
                out.append(np.where(inside & facing, value, 0.0))
        return np.r_[np.concatenate(out) / 2, (p[3:6] - start_size) / 0.008 * 4]

    scale = [0.008, 0.008, 0.04, 0.006, 0.006, 0.006]
    best = None
    for dx in (-0.01, 0.0, 0.01):
        for dyaw in (-0.05, 0.0, 0.05):
            start = np.r_[np.add(start_pose, [dx, 0, dyaw]), start_size]
            sol = least_squares(residuals, start, loss="cauchy", f_scale=1.0, x_scale=scale, diff_step=1e-4, max_nfev=60)
            if best is None or sol.cost < best.cost:
                best = sol
    values = residuals(best.x)[:-3] * 2
    return best.x, float(values[values > 0].mean())


def measure(episodes, out, gpu=False):
    gl.setup(gpu)
    import numpy as np

    from handover import replay, room_views
    from handover.config import data_dir, load_config
    from handover.world import build_model

    config = load_config(look="room")
    root = data_dir(config)
    if root is None:
        raise SystemExit("the real demos are not on this machine (config data.dir / HANDOVER_REAL_DATA)")
    model = build_model(config, config["task"]["bottle_positions"][0], config["box"]["nominal_pose"])
    rig = room_views.Rig(model, config)
    table_z = config["table"]["height_m"]
    report = {"bottle": {}, "box": {}, "finger_gap": {}}
    for episode in episodes:
        demo = replay.Demo(root / episode)
        if demo.t_left_grasp is None:
            continue
        gap, angle = finger_gap(rig, demo)
        report["finger_gap"][episode] = {"gap_m": round(gap, 4), "gripper_rad": round(angle, 3)}
        views = bottle_views(rig, demo, episode, config)
        if sum(v.camera == "wrist_l_cam" for v, _ in views) < 3:
            continue
        pos, rot = rig.pose(demo, demo.t_left_grasp + 0.2, "wrist_l_cam")
        grasp = np.array(config["task"]["grasp_point_link7"])
        start_xy = replay.bottle_pose(rig.model, rig.data, demo, 0.0, grasp, table_z)[0][:2]
        fit, rms = fit_bottle(views, start_xy, table_z)
        entry = {"x": fit[0], "y": fit[1], "sleeve_radius_m": fit[2], "sleeve_height_m": fit[3],
                 "rms_px": rms, "views": len(views)}
        cap = fit_cap(views, fit[:2], fit[2], fit[3], table_z)
        if cap:
            entry.update(cap_radius_m=cap[0][0], cap_bottom_m=cap[0][1], cap_top_m=cap[0][2], cap_rms_px=cap[1], cap_views=cap[2])
        report["bottle"][episode] = {k: round(float(v), 4) for k, v in entry.items()}
        print(episode, report["bottle"][episode], report["finger_gap"][episode], flush=True)
    for episode in BOX_EPISODES:
        demo = replay.Demo(root / episode)
        views = box_views(rig, demo, episode, config)
        fit, error = fit_box(views, config["box"]["calibration_poses"][episode], np.array(config["box"]["size_m"]), table_z)
        report["box"][episode] = {"pose": np.round(fit[:3], 4).tolist(), "size_m": np.round(fit[3:], 4).tolist(),
                                  "edge_px": round(error, 2), "views": len(views)}
        print(episode, report["box"][episode], flush=True)
    rig.close()
    out.mkdir(parents=True, exist_ok=True)
    (out / "objects.json").write_text(json.dumps(report, indent=1))
    for name, keys in (("bottle", ["sleeve_radius_m", "sleeve_height_m", "cap_radius_m", "cap_bottom_m", "cap_top_m"]),):
        for key in keys:
            values = [e[key] for e in report[name].values() if key in e]
            if values:
                q = np.percentile(values, [25, 50, 75])
                print(f"{name} {key}: median {q[1]:.4f}  quartiles {q[0]:.4f} {q[2]:.4f}  n {len(values)}")
    sizes = np.array([e["size_m"] for e in report["box"].values()])
    print("box size median", np.median(sizes, 0).round(4).tolist(), "std", sizes.std(0).round(4).tolist())
    gaps = [e["gap_m"] for e in report["finger_gap"].values()]
    print("finger gap median", round(float(np.median(gaps)), 4), "std", round(float(np.std(gaps)), 4), "n", len(gaps))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--episodes", nargs="+", default=[f"ep_{i:04d}" for i in range(1, 34)])
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parents[1] / "out/handover/room")
    parser.add_argument("--gpu", action="store_true")
    args = parser.parse_args()
    measure(args.episodes, args.out, args.gpu)


if __name__ == "__main__":
    main()
