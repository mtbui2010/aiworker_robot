"""Measure the room from the demos: match features between calibrated views, correct the camera mounts, triangulate.

  python sim/handover/room_measure.py [--gpu] [--out sim/out/handover/room]

1. SIFT matches between pairs of views, kept when they roughly obey the epipolar line of the forward kinematics poses.
2. The camera mounts and focals are refined on those matches and on the hand-picked landmarks of calibrate.py; part of
   the matches is held out. Epipolar and landmark errors are printed before and after.
3. Writes points.npz (triangulated world points) and mounts.json. The numbers of config.json "room" were read from this
   output and from ray hits of picked pixels; nothing changes config by itself.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from handover import gl  # noqa: E402

MIN_ANGLE_DEG, MAX_REPROJ_PX, LOOSE_EPIPOLAR_PX, RATIO = 3.0, 2.0, 12.0, 0.8
CAMERAS = ("head_cam", "wrist_l_cam", "wrist_r_cam")
# how far a refined mount may sensibly move: position (m) x3, rotation (rad) x3, focal (px)
# the head camera, fitted to 2 px already, stays where it is
PRIORS = {"head_cam": [1e-5] * 6 + [1e-3],
          "wrist_l_cam": [0.008] * 3 + [0.04] * 3 + [6.0],
          "wrist_r_cam": [0.008] * 3 + [0.04] * 3 + [6.0]}
HELD_OUT = 4  # every HELD_OUT-th match is kept out of the fit, to report an honest error
LANDMARK_SHARE = 1.0
CV_OF_LINK = [[0, 0, 1], [-1, 0, 0], [0, -1, 0]]  # link frame x forward, y left, z up -> OpenCV x right, y down, z forward


def features(view, sift, clahe):
    """(pixels, descriptors) outside the view's mask."""
    import cv2
    import numpy as np

    grey = clahe.apply(cv2.cvtColor(view.image, cv2.COLOR_BGR2GRAY))
    keys, desc = sift.detectAndCompute(grey, (~view.mask).astype(np.uint8) * 255)
    return np.array([k.pt for k in keys], float).reshape(-1, 2), desc


def sampson(rays_a, rays_b, centre_a, centre_b, focal_a, focal_b):
    """Epipolar misfit of matched world rays, in pixels (first order)."""
    import numpy as np

    base = centre_b - centre_a
    base = base / np.linalg.norm(base, axis=-1, keepdims=True)
    normal_a, normal_b = np.cross(base, rays_a), np.cross(base, rays_b)
    triple = (rays_b * normal_a).sum(1)  # zero when both rays lie in one plane with the baseline
    scale = np.sqrt(np.linalg.norm(normal_a, axis=1) ** 2 / focal_b**2 + np.linalg.norm(normal_b, axis=1) ** 2 / focal_a**2)
    return triple / np.maximum(scale, 1e-9)


def triangulate(a, b, pixels_a, pixels_b):
    """Midpoint of the two rays of each match: (points, ray angle in degrees)."""
    import numpy as np

    ra, rb = a.rays(pixels_a), b.rays(pixels_b)
    w = a.pos - b.pos
    dot = (ra * rb).sum(1)
    denom = np.maximum(1 - dot**2, 1e-9)
    ta = (dot * (rb @ w) - ra @ w) / denom
    tb = (rb @ w - dot * (ra @ w)) / denom
    points = (a.pos + ta[:, None] * ra + b.pos + tb[:, None] * rb) / 2
    return points, np.degrees(np.arccos(np.clip(dot, -1, 1)))


def match_pairs(views, found, matcher):
    """[(i, j, pixels_i, pixels_j)] of the view pairs with a usable baseline and a shared direction."""
    import numpy as np

    out = []
    for i, a in enumerate(views):
        for j in range(i + 1, len(views)):
            b = views[j]
            (pa, da), (pb, db) = found[i], found[j]
            usable = 0.12 < np.linalg.norm(a.pos - b.pos) < 1.6 and a.rot[:, 2] @ b.rot[:, 2] > np.cos(np.radians(50))
            if not usable or da is None or db is None or len(pa) < 2 or len(pb) < 2:
                continue
            both = [m for m in matcher.knnMatch(da, db, k=2) if len(m) == 2 and m[0].distance < RATIO * m[1].distance]
            if not both:
                continue
            xa, xb = pa[[m[0].queryIdx for m in both]], pb[[m[0].trainIdx for m in both]]
            err = sampson(a.rays(xa), b.rays(xb), a.pos, b.pos, a.focal, b.focal)
            keep = np.abs(err) < LOOSE_EPIPOLAR_PX
            if keep.sum() >= 4:
                out.append((i, j, xa[keep], xb[keep]))
    return out


def landmarks(config):
    """{camera: errors(pos, rot_link, focal) -> px} of the hand-picked landmarks of calibrate.py. The box poses, box size
    and table height stay as the head fit found them, which ties all three cameras to one world."""
    import json as _json

    import numpy as np

    from handover import calibrate
    from handover.config import HERE

    marks = _json.loads((HERE / "landmarks.json").read_text())
    demos = calibrate.Demos(config)
    head = calibrate.fit_head(demos, marks, config)
    bodies = {ep: demos.body(ep, 0.0, "head_link2") for ep in marks["box_head"]}

    def head_errors(pos, rot, focal):
        out = []
        for ep, rows in marks["box_head"].items():
            world = calibrate.box_world(rows, head["poses"][ep], head["box_size"], head["table_z"])
            px = calibrate.project(world, *bodies[ep], pos, rot, focal, (672, 376))
            out += list(px - np.array([r[3:5] for r in rows]))
        return np.array(out)

    return {"head_cam": head_errors, "wrist_l_cam": calibrate.left_wrist_points(demos, head)[0],
            "wrist_r_cam": calibrate.right_wrist_points(demos, head, marks)[0]}


def refine_mounts(views, pairs, links, config, anchors):
    """Fit position, rotation and focal of the robot cameras to the matches and the landmarks: ({camera: mount}, errors).

    The priors keep each mount near the configured one (the head, fitted to 2 px already, much nearer)."""
    import numpy as np
    from scipy.optimize import least_squares
    from scipy.sparse import lil_matrix
    from scipy.spatial.transform import Rotation

    cv_of_link = np.array(CV_OF_LINK, float)
    n_params = 7 * len(CAMERAS)
    index = np.array([(i, j) for i, j, xa, _ in pairs for _ in range(len(xa))])
    pixels = [np.concatenate([p[k] for p in pairs]) for k in (2, 3)]
    link_pos = np.array([links[n][0] for n in range(len(views))])
    link_rot = np.array([links[n][1] for n in range(len(views))])
    which = np.array([CAMERAS.index(v.camera) for v in views])
    centre_px = np.array([[v.size[0] / 2 - 0.5, v.size[1] / 2 - 0.5] for v in views])

    def mount(x, name):
        cam, step = config["cameras"][name], x[7 * CAMERAS.index(name):7 * CAMERAS.index(name) + 7]
        rot = np.array(cam["rot_link"]) @ Rotation.from_rotvec(step[3:6]).as_matrix()
        return np.array(cam["pos"]) + step[:3], rot, cam["focal_px"] + step[6]

    def poses(x):
        pos, rot, focal = np.zeros((len(views), 3)), np.zeros((len(views), 3, 3)), np.zeros(len(views))
        for k, name in enumerate(CAMERAS):
            local_pos, local_rot, f = mount(x, name)
            sel = which == k
            pos[sel] = link_pos[sel] + link_rot[sel] @ local_pos
            rot[sel] = link_rot[sel] @ local_rot @ cv_of_link
            focal[sel] = f
        return pos, rot, focal

    def errors(x, rows):
        pos, rot, focal = poses(x)
        rays = []
        for k in range(2):
            view = index[rows, k]
            local = np.c_[(pixels[k][rows] - centre_px[view]) / focal[view][:, None], np.ones(len(rows))]
            world = np.einsum("nij,nj->ni", rot[view], local)
            rays.append(world / np.linalg.norm(world, axis=1, keepdims=True))
        i, j = index[rows, 0], index[rows, 1]
        return sampson(rays[0], rays[1], pos[i], pos[j], focal[i], focal[j])

    def marked(x, name):
        return anchors[name](*mount(x, name))

    rows = np.arange(len(index))
    train, test = rows[rows % HELD_OUT != 0], rows[rows % HELD_OUT == 0]
    zero = np.zeros(n_params)
    scale = np.concatenate([PRIORS[name] for name in CAMERAS])
    weight = np.sqrt(len(train) / 100)  # the prior counts like a hundredth of the matches each
    sizes = [marked(zero, name).size for name in CAMERAS]
    heavy = np.sqrt(LANDMARK_SHARE * len(train) / sum(sizes))  # the landmarks together weigh LANDMARK_SHARE of the matches

    def residuals(x):
        return np.r_[errors(x, train), *(heavy * marked(x, name).ravel() / 3 for name in CAMERAS), weight * x / scale]

    pattern = lil_matrix((len(train) + sum(sizes) + n_params, n_params), dtype=int)
    row = len(train)
    for k in range(len(CAMERAS)):
        hit = np.flatnonzero((which[index[train, 0]] == k) | (which[index[train, 1]] == k))
        pattern[hit, 7 * k:7 * k + 7] = 1
        pattern[row:row + sizes[k], 7 * k:7 * k + 7] = 1
        row += sizes[k]
    pattern[row:, :] = np.eye(n_params, dtype=int)
    sol = least_squares(residuals, zero, loss="soft_l1", f_scale=1.5, x_scale=scale, jac_sparsity=pattern)
    stats = {label: round(float(np.median(np.abs(errors(x, test)))), 2) for label, x in (("before", zero), ("after", sol.x))}
    for name in CAMERAS:  # median landmark distance, px: configured mount, refined mount
        stats[f"landmarks_{name}"] = [round(float(np.median(np.linalg.norm(marked(x, name), axis=1))), 2)
                                      for x in (zero, sol.x)]
    pos, rot, focal = poses(sol.x)
    for n, view in enumerate(views):
        view.pos, view.rot, view.focal = pos[n], rot[n], float(focal[n])
    mounts = {}
    for name in CAMERAS:
        local_pos, local_rot, f = mount(sol.x, name)
        mounts[name] = {"focal_px": round(float(f), 2), "pos": np.round(local_pos, 5).tolist(),
                        "rot_link": np.round(local_rot, 6).tolist()}
    return mounts, {**stats, "matches": len(index), "held_out": len(test)}


def cloud_of(views, pairs):
    """Points that pass the angle and reprojection tests: (n, 5) of x, y, z, error px, ray angle."""
    import numpy as np

    cloud = []
    for i, j, xa, xb in pairs:
        a, b = views[i], views[j]
        points, angle = triangulate(a, b, xa, xb)
        keep, error = angle > MIN_ANGLE_DEG, np.zeros(len(points))
        for view, pixels in ((a, xa), (b, xb)):
            shown, depth = view.project(points)
            err = np.linalg.norm(shown - pixels, axis=1)
            error = np.maximum(error, err)
            keep &= (depth > 0.1) & (depth < 12) & (err < MAX_REPROJ_PX)
        cloud.append(np.c_[points, error, angle][keep])
    return np.concatenate(cloud)


def measure(episodes, out, gpu=False):
    gl.setup(gpu)
    import cv2
    import mujoco
    import numpy as np

    from handover import replay, room_views
    from handover.config import data_dir, load_config
    from handover.world import build_model

    config = load_config(look="photo")  # the refinement always starts from the old mounts
    root = data_dir(config)
    if root is None:
        raise SystemExit("the real demos are not on this machine (config data.dir / HANDOVER_REAL_DATA)")
    model = build_model(config, config["task"]["bottle_positions"][0], config["box"]["nominal_pose"])
    rig = room_views.Rig(model, config)
    views = room_views.collect(rig, root, episodes)
    links = []
    for view in views:
        demo = replay.Demo(root / (view.episode if view.episode != "median" else episodes[0]))
        replay.set_robot(model, rig.data, *demo.at(view.t))
        mujoco.mj_kinematics(model, rig.data)
        body = model.body(config["cameras"][view.camera]["body"]).id
        links.append((rig.data.xpos[body].copy(), rig.data.xmat[body].reshape(3, 3).copy()))
    rig.close()
    sift, matcher = cv2.SIFT_create(nfeatures=1500, contrastThreshold=0.01), cv2.BFMatcher(cv2.NORM_L2)
    clahe = cv2.createCLAHE(2.0, (8, 8))
    pairs = match_pairs(views, [features(v, sift, clahe) for v in views], matcher)
    mounts, stats = refine_mounts(views, pairs, links, config, landmarks(config))
    cloud = cloud_of(views, pairs)
    out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out / "points.npz", points=cloud[:, :3], error=cloud[:, 3], angle=cloud[:, 4])
    (out / "mounts.json").write_text(json.dumps({"epipolar_px": stats, "cameras": mounts}, indent=1))
    print(f"{len(views)} views, {len(cloud)} points; epipolar px on held-out matches: {stats}")
    print(json.dumps(mounts))
    for axis, name in enumerate("xyz"):
        hist, edges = np.histogram(cloud[:, axis], bins=np.arange(-5, 6.01, 0.05))
        peaks = sorted(np.argsort(hist)[::-1][:12])
        print(name, " ".join(f"{edges[k]:+.2f}:{hist[k]}" for k in peaks))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--episodes", nargs="+", default=[f"ep_{i:04d}" for i in range(1, 17)])
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parents[1] / "out/handover/room")
    parser.add_argument("--gpu", action="store_true")
    args = parser.parse_args()
    measure(args.episodes, args.out, args.gpu)


if __name__ == "__main__":
    main()
