"""Fit the three cameras and the scene sizes to the real demo frames; print pixel errors and save overlay pictures.

  python sim/handover/calibrate.py          (needs the demo data; CPU only, nothing is rendered)

Landmarks: box corners and the standing bottle picked by hand (landmarks.json), and the green bottle found by colour in
the left wrist frame of every demo. The robot's place of each landmark comes from forward kinematics of the recorded
joints. Start = the camera mount of the URDF and the makers' field of view. The fitted numbers are printed as the
config.json blocks; config.json is only changed by hand.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cv2
import mujoco
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation

from handover import replay
from handover.config import HERE, OUT_DIR, data_dir, load_config
from handover.world import build_model

# the URDF mounts (profile/ffw_sg2/ffw_sg2_follower.urdf): zed_joint chain to the left lens; camera_{left,right}_joint chain
HEAD_POS = np.array([0.0238122, 0.02498, -0.01096])
WRIST_ROT = Rotation.from_euler("xyz", [-np.pi / 2, 1.66678943569, 0]).as_matrix()
WRIST_POS = np.array([0.108236, -0.021, -0.062552]) + WRIST_ROT @ [0.01085, 0.009, 0.021]
# vertical field of view of the data sheets (ZED Mini, RealSense D405), as remembered: not checked against a document
SPEC_VFOV = {"head": 60.0, "wrist": 58.0}
ABOVE_GRASP_M = 0.033  # cap top above the left grasp centre, solved from left wrist frames while the bottle is held
ANGLES = np.linspace(0, 2 * np.pi, 24, endpoint=False)


def focal(vfov, height):
    return height / 2 / np.tan(np.radians(vfov) / 2)


def project(points, body_pos, body_rot, pos, rot, f, size):
    """Pixels of world points for a camera mounted at (pos, rot: x forward, y left, z up) on a body."""
    centre = body_pos + body_rot @ pos
    local = (np.asarray(points) - centre) @ (body_rot @ rot)
    return np.stack([size[0] / 2 - f * local[..., 1] / local[..., 0], size[1] / 2 - f * local[..., 2] / local[..., 0]], -1)


class Demos:
    """Body poses and bottle positions of the demos, from the sim's own forward kinematics."""

    def __init__(self, config):
        self.root = data_dir(config)
        if self.root is None:
            raise SystemExit("the real demos are not on this machine (config data.dir / HANDOVER_REAL_DATA)")
        self.model = build_model(config, config["task"]["bottle_positions"][0], config["box"]["nominal_pose"])
        self.data = mujoco.MjData(self.model)
        self.grasp = np.array(config["task"]["grasp_point_link7"])
        self.demos = {p.name: replay.Demo(p) for p in sorted(self.root.glob("ep_*"))}

    def body(self, ep, t, name):
        demo = self.demos[ep]
        replay.set_robot(self.model, self.data, *demo.at(t))
        i = self.model.body(name).id
        return self.data.xpos[i].copy(), self.data.xmat[i].reshape(3, 3).copy()

    def grasp_point(self, ep):
        """World point between the left fingers when they close on the bottle, and where the bottle's axis stands."""
        demo = self.demos[ep]
        pos, rot = self.body(ep, demo.t_left_grasp + 0.2, "arm_l_link7")
        point = pos + rot @ self.grasp
        approach = -rot[:2, 2] / np.linalg.norm(rot[:2, 2])
        return point, point[:2] + 0.002 * approach


def box_world(rows, pose, size, table_z):
    x, y, yaw = pose
    turn = np.array([[np.cos(yaw), -np.sin(yaw)], [np.sin(yaw), np.cos(yaw)]])
    local = np.array([[r[0] * size[0] / 2, r[1] * size[1] / 2] for r in rows])
    return np.c_[local @ turn.T + [x, y], [table_z + r[2] * size[2] for r in rows]]


def fit_head(demos, marks, config):
    """Head camera, table height, bottle height and radius, box size and poses, all from the head frames."""
    body = {ep: demos.body(ep, 0.0, "head_link2") for ep in {*marks["box_head"], *marks["bottle_head"]}}
    grasp = {ep: demos.grasp_point(ep) for ep in marks["bottle_head"]}
    boxes = list(marks["box_head"])

    def camera(x, ep, points):
        rot = Rotation.from_rotvec(x[1:4]).as_matrix()
        return project(points, *body[ep], HEAD_POS + x[4:7], rot, x[0], (672, 376))

    def errors(x):
        table_z, height, radius = x[7:10]
        size, poses = x[10:13], x[13:].reshape(-1, 3)
        box, bottle, soft = [], [], []
        for pose, ep in zip(poses, boxes):
            rows = marks["box_head"][ep]
            box += list(camera(x, ep, box_world(rows, pose, size, table_z)) - np.array([r[3:5] for r in rows]))
        for ep, (cu, cv_, bu, bv) in marks["bottle_head"].items():
            point, axis = grasp[ep]
            eye = body[ep][0] + body[ep][1] @ HEAD_POS
            away = (axis - eye[:2]) / np.linalg.norm(axis - eye[:2])
            bottle.append(camera(x, ep, [*axis, table_z + height]) - [cu, cv_])
            bottle.append(camera(x, ep, [*(axis - radius * away), table_z]) - [bu, bv])
            soft.append((table_z + height - (point[2] + ABOVE_GRASP_M)) / 0.012)
        return np.array(box), np.array(bottle), np.array(soft)

    spec = focal(SPEC_VFOV["head"], 376)

    def residuals(x):
        box, bottle, soft = errors(x)
        prior = [x[1] / 0.03, x[2] / 0.04, x[3] / 0.03, *(x[4:7] / 0.01), (x[0] - spec) / 60, (x[9] - 0.022) / 0.002]
        return np.r_[box.ravel() / 3, bottle.ravel() / 3, soft, prior]

    start_poses = [[0.63, -0.15, yaw] for yaw in (-1.0, -0.1, 1.9, 0.75)]
    x0 = np.r_[spec, np.zeros(6), 0.70, 0.16, 0.022, 0.30, 0.17, 0.12, np.ravel(start_poses)]
    sol = least_squares(residuals, x0, loss="soft_l1")
    # "before": the URDF mount and the data sheet's lens, with the scene itself already fitted
    before = sol.x.copy()
    before[:7] = [spec, 0, 0, 0, 0, 0, 0]
    stats = {}
    for label, x in (("before", before), ("after", sol.x)):
        box, bottle, _ = errors(x)
        stats[label] = float(np.median(np.linalg.norm(np.r_[box, bottle], axis=1)))
    x = sol.x
    return {"focal": x[0], "pos": HEAD_POS + x[4:7], "rot": Rotation.from_rotvec(x[1:4]).as_matrix(), "table_z": x[7],
            "bottle_height": x[8], "bottle_radius": x[9], "box_size": x[10:13],
            "poses": dict(zip(boxes, x[13:].reshape(-1, 3))), "error_px": stats}


def _green(frame):
    mask = cv2.inRange(cv2.cvtColor(frame, cv2.COLOR_BGR2HSV), (65, 110, 25), (100, 255, 255))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    if count < 2:
        return None
    k = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    x, y, w, h, area = stats[k]
    if area < 400 or x <= 1 or y <= 1 or x + w >= frame.shape[1] - 1 or y + h >= frame.shape[0] - 1:
        return None  # too small or cut by the border
    ys, xs = np.nonzero(labels == k)
    return np.array([np.percentile(xs, 0.5), np.percentile(xs, 99.5), np.median(ys)])


def fit_wrist(residual_points, config):
    """A wrist camera from the URDF mount: residual_points(pos, rot, f) -> pixel errors (n, k)."""
    spec = focal(SPEC_VFOV["wrist"], 240)

    def camera(x):
        return WRIST_POS + x[:3], WRIST_ROT @ Rotation.from_rotvec(x[3:6]).as_matrix(), x[6]

    def residuals(x):
        return np.r_[residual_points(*camera(x)).ravel() / 3, x[:3] / 0.008, x[3:6] / 0.06, (x[6] - spec) / 12]

    start = np.r_[np.zeros(6), spec]
    sol = least_squares(residuals, start, loss="soft_l1")
    stats = {label: float(np.median(np.linalg.norm(residual_points(*camera(x)), axis=1)))
             for label, x in (("before", start), ("after", sol.x))}
    pos, rot, f = camera(sol.x)
    return {"focal": f, "pos": pos, "rot": rot, "error_px": stats}


def left_wrist_points(demos, head):
    """The standing bottle's ends and middle in the left wrist frame of every demo where all of it shows."""
    seen = []
    for ep, demo in demos.demos.items():
        blob = _green(cv2.imread(str(demo.frame_path("wrist_l", 0.0))))
        if blob is None or demo.t_left_grasp is None:
            continue
        _, axis = demos.grasp_point(ep)
        seen.append((axis, demos.body(ep, 0.0, "arm_l_link7"), blob))
    radius, green = head["bottle_radius"], head["bottle_height"] - 0.033  # the sleeve ends below neck and cap

    def errors(pos, rot, f):
        out = []
        for axis, body, (u0, u1, v) in seen:
            ring = axis + radius * np.c_[np.cos(ANGLES), np.sin(ANGLES)]
            points = np.vstack([np.c_[ring, np.full(len(ring), head["table_z"] + z)] for z in (0.0, green)])
            px = project(points, *body, pos, rot, f, (424, 240))
            out.append([px[:, 0].min() - u0, px[:, 0].max() - u1, (px[:, 1].min() + px[:, 1].max()) / 2 - v])
        return np.array(out)

    return errors, len(seen)


def right_wrist_points(demos, head, marks):
    bodies = {ep: demos.body(ep, 0.0, "arm_r_link7") for ep in marks["box_wrist_r"]}

    def errors(pos, rot, f):
        out = []
        for ep, rows in marks["box_wrist_r"].items():
            px = project(box_world(rows, head["poses"][ep], head["box_size"], head["table_z"]), *bodies[ep], pos, rot, f,
                         (424, 240))
            out += list(px - np.array([r[3:5] for r in rows]))
        return np.array(out)

    return errors, sum(len(r) for r in marks["box_wrist_r"].values())


def overlay(demos, head, marks, out):
    """The fitted box drawn on the real first frames of the calibration demos (head and right wrist)."""
    corners = [[sx, sy, top] for top in (1, 0) for sx, sy in ((-1, 1), (1, 1), (1, -1), (-1, -1))]
    edges = [(0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7)]
    for cam, body_name, key, stream, size in (("head_cam", "head_link2", "box_head", "head", (672, 376)),
                                              ("wrist_r_cam", "arm_r_link7", "box_wrist_r", "wrist_r", (424, 240))):
        fitted = head if cam == "head_cam" else head["right"]
        tiles = []
        for ep in marks[key]:
            frame = cv2.imread(str(demos.demos[ep].frame_path(stream, 0.0)))
            body = demos.body(ep, 0.0, body_name)
            world = box_world(corners, head["poses"][ep], head["box_size"], head["table_z"])
            px = project(world, *body, fitted["pos"], fitted["rot"], fitted["focal"], size)
            for a, b in edges:
                cv2.line(frame, tuple(px[a].astype(int)), tuple(px[b].astype(int)), (0, 255, 0), 1, cv2.LINE_AA)
            for row in marks[key][ep]:
                cv2.drawMarker(frame, (int(row[3]), int(row[4])), (0, 0, 255), cv2.MARKER_CROSS, 8, 1)
            cv2.putText(frame, ep, (6, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1)
            tiles.append(frame)
        cv2.imwrite(str(out / f"calibration_{cam}.jpg"), np.vstack([np.hstack(tiles[:2]), np.hstack(tiles[2:])]))


def main():
    config = load_config()
    marks = json.loads((HERE / "landmarks.json").read_text())
    demos = Demos(config)
    head = fit_head(demos, marks, config)
    wrists = {}
    for name, (errors, count) in (("wrist_l_cam", left_wrist_points(demos, head)),
                                  ("wrist_r_cam", right_wrist_points(demos, head, marks))):
        wrists[name] = {**fit_wrist(errors, config), "count": count}
    head["right"] = wrists["wrist_r_cam"]
    out = OUT_DIR / "calibration"
    out.mkdir(parents=True, exist_ok=True)
    overlay(demos, head, marks, out)
    cameras = {"head_cam": head, **wrists}
    report = {"table_height_m": round(float(head["table_z"]), 4), "bottle_height_m": round(float(head["bottle_height"]), 4),
              "bottle_radius_m": round(float(head["bottle_radius"]), 4), "box_size_m": np.round(head["box_size"], 3).tolist(),
              "median_error_px": {n: {k: round(v, 1) for k, v in c["error_px"].items()} for n, c in cameras.items()},
              "cameras": {n: {"focal_px": round(float(c["focal"]), 2), "pos": np.round(c["pos"], 5).tolist(),
                              "rot_link": np.round(c["rot"], 6).tolist()} for n, c in cameras.items()}}
    (out / "fit.json").write_text(json.dumps(report, indent=1))
    print(json.dumps({k: v for k, v in report.items() if k != "cameras"}))
    for name, cam in report["cameras"].items():
        print(name, json.dumps(cam))
    print(f"wrist_l: {wrists['wrist_l_cam']['count']} demos; wrist_r: {wrists['wrist_r_cam']['count']} picked corners")
    print(f"pictures and fit.json in {out}")


if __name__ == "__main__":
    main()
