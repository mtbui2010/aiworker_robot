"""Surface pictures for the sim, cut from the real demo frames through the calibrated cameras.

Every robot camera gets its own picture of each table, the far wall and the laptop, taken from its own frames first
(the other cameras fill what it does not see), so its start view matches what it really saw: a flat picture of a wall
or a chair is only right from the viewpoint it came from. The frames are the per-pixel median of the first frames of
all demos (bottle and box move between demos, so they drop out); the box faces are single frames with a known box
pose. Written to sim/out (private frames are not committed). Without the data the model has plain colours.
"""
import hashlib
import json

import cv2
import mujoco
import numpy as np

from handover import replay, room_textures
from handover.config import OUT_DIR, data_dir
from handover.world import (
    BOX,
    ROBOT_CAMERAS,
    backdrop_corners,
    box_face_corners,
    build_model,
    laptop_screen_corners,
    room_walls,
    set_start,
    table_bounds,
    view_option,
)

STREAM = {"head_cam": "head", "wrist_l_cam": "wrist_l", "wrist_r_cam": "wrist_r"}
CACHE = OUT_DIR / "assets"
VERSION = 12  # raise when the way the pictures are cut changes: the cache is keyed on it
ROOM_VERSION = 8  # the same for the room look (room_textures.py)
CLUTTER_GEOMS = ("laptop", "water_bottle", "battery", "white_box")
GRAZING = 0.28  # sine of the smallest angle to a table at which a camera's pixels are taken
GHOSTS_X, GHOSTS_Y = 0.935, 0.02  # table texels nearer than this and right of this are plain wood (assumed, by eye)


class View:
    """One calibrated camera at the start pose: project world points, know which geom each pixel shows."""

    def __init__(self, model, data, camera, seg):
        cam = model.camera(camera).id
        self.pos, self.mat = data.cam_xpos[cam].copy(), data.cam_xmat[cam].reshape(3, 3).copy()
        self.focal = seg.shape[0] / 2 / np.tan(np.radians(model.cam_fovy[cam]) / 2)
        self.seg = seg

    def project(self, points):
        """(pixels, in front) of world points (..., 3)."""
        local = (points - self.pos) @ self.mat  # MuJoCo camera: x right, y up, looking along -z
        depth = -local[..., 2]
        safe = np.where(depth > 1e-3, depth, 1.0)
        height, width = self.seg.shape
        u = width / 2 + self.focal * local[..., 0] / safe
        v = height / 2 - self.focal * local[..., 1] / safe
        return np.stack([u, v], -1), depth > 1e-3


def camera_views(model, data, sizes):
    """Views of the robot cameras with a segmentation render of the untextured world."""
    out = {}
    for name in ROBOT_CAMERAS:
        width, height = sizes[name]
        with mujoco.Renderer(model, height=height, width=width) as renderer:
            renderer.enable_segmentation_rendering()
            renderer.update_scene(data, camera=name, scene_option=view_option(name))
            seg = renderer.render()[..., 0].copy()
        out[name] = View(model, data, name, seg)
    return out


def warp_quad(image, pixels, size):
    """The picture inside the quad `pixels` (TL, TR, BR, BL) straightened to size (w, h)."""
    w, h = size
    target = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    return cv2.warpPerspective(image, cv2.getPerspectiveTransform(np.float32(pixels), target), (w, h),
                               borderMode=cv2.BORDER_REPLICATE)


def sample(points, order, views, images, allowed, normal=None):
    """Colour of each world point from the first camera of `order` that may give it: (picture, seen mask).

    With the surface's `normal`, a camera looking along the surface (under GRAZING) does not count: it only smears."""
    picture, seen = np.zeros((*points.shape[:-1], 3), np.float32), np.zeros(points.shape[:-1], bool)
    for name in order:
        view, image = views[name], images[name]
        pixels, front = view.project(points)
        u, v = np.round(pixels[..., 0]).astype(int), np.round(pixels[..., 1]).astype(int)
        inside = front & (u >= 0) & (v >= 0) & (u < image.shape[1]) & (v < image.shape[0])
        ok = np.zeros_like(seen)
        ok[inside] = allowed[name][v[inside], u[inside]]
        take = ok & ~seen
        if normal is not None:
            ray = view.pos - points
            take &= np.abs(ray @ normal) > GRAZING * np.linalg.norm(ray, axis=-1)
        colours = cv2.remap(image, pixels[..., 0].astype(np.float32), pixels[..., 1].astype(np.float32), cv2.INTER_LINEAR)
        picture[take] = colours[take]
        seen |= take
    return picture, seen


def fill_wood(picture, seen, patch):
    """Fill unseen texels with mirrored tiles of a clean wood patch, shifted to the seen wood's brightness."""
    h, w = seen.shape
    pair = np.concatenate([patch, patch[:, ::-1]], axis=1)
    tile = np.concatenate([pair, pair[::-1]], axis=0)  # mirrored: no seams between the copies
    cover = np.tile(tile, (h // tile.shape[0] + 1, w // tile.shape[1] + 1, 1))[:h, :w]
    if seen.sum() > 100:
        cover = cover + (np.median(picture[seen], axis=0) - np.median(patch.reshape(-1, 3), axis=0))
    weight = cv2.GaussianBlur(seen.astype(np.float32), (0, 0), 7) * seen  # feather into the seen part
    return picture * weight[..., None] + cover * (1 - weight[..., None])


def plane_points(corners, width, height):
    """World points of a rectangle's texels; corners TL, TR, BR, BL."""
    tl, tr, _, bl = np.array(corners, float)
    u, v = (np.arange(width) + 0.5) / width, (np.arange(height) + 0.5) / height
    return tl + u[None, :, None] * (tr - tl) + v[:, None, None] * (bl - tl)


def _box_world(corners, pose, table_z):
    x, y, yaw = pose
    c, s = np.cos(yaw), np.sin(yaw)
    return np.array(corners) @ np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]]) + [x, y, table_z]


def _geoms(model, *prefixes):
    """Geom ids whose mesh, geom or body name starts with a prefix."""
    out = set()
    for g in range(model.ngeom):
        names = [model.geom(g).name, model.body(model.geom_bodyid[g]).name]
        if model.geom_type[g] == mujoco.mjtGeom.mjGEOM_MESH:
            names.append(model.mesh(model.geom_dataid[g]).name)
        if any(n.startswith(p) for n in names for p in prefixes):
            out.add(g)
    return out


def _exclude(model, views, config, table_z):
    """Per camera: pixels no surface may take (robot, clutter in front, and wherever a box stood in some demo)."""
    robot = _geoms(model, "arm_", "gripper_", "head_")
    out = {}
    for name, view in views.items():
        mask = np.isin(view.seg, list(robot)).astype(np.uint8)
        for pose in [*config["box"]["calibration_poses"].values(), config["box"]["nominal_pose"]]:
            corners = [q for face in box_face_corners(config["box"]["size_m"]).values() for q in face]
            pixels, front = view.project(_box_world(corners, pose, table_z))
            if front.all():
                cv2.fillConvexPoly(mask, cv2.convexHull(pixels.astype(np.int32)), 1)
        out[name] = cv2.dilate(mask, np.ones((13, 13), np.uint8)) > 0
    return out


def _clutter_masks(model, data, sizes, config, views):
    """Per camera: pixels covered by a modelled clutter item, grown to swallow the mismatch of its outline."""
    ids = set()
    for g in range(model.ngeom):
        if model.geom_type[g] == mujoco.mjtGeom.mjGEOM_MESH:
            if model.mesh(model.geom_dataid[g]).name.startswith("mesh_laptop"):
                ids.add(g)
        elif model.geom_bodyid[g] == 0 and model.geom_group[g] == 0 and model.geom_contype[g] == 0:
            if model.geom_type[g] in (mujoco.mjtGeom.mjGEOM_CYLINDER, mujoco.mjtGeom.mjGEOM_BOX) and model.geom_pos[g][2] > 0.5:
                ids.add(g)  # water bottle, battery, white box
    return {n: cv2.dilate(np.isin(v.seg, list(ids)).astype(np.uint8), np.ones((17, 17), np.uint8)) > 0 for n, v in views.items()}


def _extra_views(model, data, config, root, table_z, sizes, gains):
    """{camera: [(key, view, image, allowed-base)]}: frames at later instants, with the robot posed from its joints."""
    out = {}
    for camera, episode, t in config["texture_views"]["views"]:
        demo = replay.Demo(root / episode)
        replay.pose_scene(model, data, demo, t, config, config["box"]["calibration_poses"][episode], table_z)
        width, height = sizes[camera]
        with mujoco.Renderer(model, height=height, width=width) as renderer:
            renderer.enable_segmentation_rendering()
            renderer.update_scene(data, camera=camera, scene_option=view_option(camera))
            seg = renderer.render()[..., 0].copy()
        view = View(model, data, camera, seg)
        image = cv2.imread(str(demo.frame_path(STREAM[camera], t))).astype(np.float32)
        hidden = _geoms(model, "arm_", "gripper_", "head_", "pick_bottle", BOX)
        mask = cv2.dilate(np.isin(seg, list(hidden)).astype(np.uint8), np.ones((15, 15), np.uint8)) > 0
        out[f"{camera}@{episode}@{t}"] = (camera, view, image, mask)
    return out


def _medians(root, episodes=None):
    images = {}
    folders = [root / e for e in episodes] if episodes else sorted(root.glob("ep_*"))
    for name in ROBOT_CAMERAS:
        frames = [cv2.imread(str(ep / STREAM[name] / "000000.jpg")) for ep in folders]
        images[name] = np.median(np.stack([f for f in frames if f is not None]), axis=0).astype(np.float32)
    return images


def _exposure(images, views, config, table_z):
    """Brightness of each camera against the head camera (one number), from table points both see."""
    x0, x1, y0, y1 = table_bounds(config["table"]["outlines"]["near_left"])
    points = plane_points([[x1, y1, table_z], [x1, y0, table_z], [x0, y0, table_z], [x0, y1, table_z]], 200, 200)
    everywhere = {n: views[n].seg >= 0 for n in ROBOT_CAMERAS}
    head, head_seen = sample(points, ["head_cam"], views, images, everywhere)
    out = {}
    for name in ROBOT_CAMERAS:
        picture, seen = sample(points, [name], views, images, everywhere)
        both = seen & head_seen
        ratio = np.median(picture[both].mean(-1)) / np.median(head[both].mean(-1)) if both.sum() > 100 else 1.0
        out[name] = round(float(np.clip(ratio, 0.4, 1.5)), 3)
    return out


def _box_faces(config, root, views, table_z):
    """{face: {camera: (picture, camera it mostly comes from)}}: the camera's own best view, else another's.

    A view may show only part of a face (cut by the frame border); the rest comes from the next best views."""
    out = {}
    for face, corners in box_face_corners(config["box"]["size_m"]).items():
        size = (int(np.linalg.norm(np.subtract(corners[1], corners[0])) * 1200),
                int(np.linalg.norm(np.subtract(corners[3], corners[0])) * 1200))
        target = np.float32([[0, 0], [size[0], 0], [size[0], size[1]], [0, size[1]]])
        seen = []  # (score, camera, picture, visible mask)
        for ep, pose in config["box"]["calibration_poses"].items():
            world = _box_world(corners, pose, table_z)
            normal = np.cross(world[3] - world[0], world[1] - world[0])
            for name, view in views.items():
                pixels, front = view.project(world)
                if not front.all() or normal @ (view.pos - world.mean(0)) <= 0:
                    continue
                frame = cv2.imread(str(root / ep / STREAM[name] / "000000.jpg")).astype(np.float32)
                matrix = cv2.getPerspectiveTransform(np.float32(pixels), target)
                inside = cv2.warpPerspective(np.ones(frame.shape[:2], np.uint8), matrix, size) > 0
                if inside.mean() > 0.2:
                    area = min(cv2.contourArea(pixels.astype(np.float32)), float(np.prod(frame.shape[:2])))
                    seen.append((area * inside.mean(), name, warp_quad(frame, pixels, size), inside))
        if not seen:
            continue
        seen.sort(key=lambda s: -s[0])
        for camera in ROBOT_CAMERAS:
            order = [s for s in seen if s[1] == camera] + [s for s in seen if s[1] != camera]
            picture, filled = order[0][2].copy(), order[0][3].copy()
            for _, _, other, inside in order[1:]:
                take = inside & ~filled
                picture[take], filled = other[take], filled | take
            out.setdefault(f"box_{face}", {})[camera] = (picture, order[0][1])
    return out


def build(config, table_height=None):
    """({surface: {camera: PNG path}}, {camera: exposure}); ({}, None) without the real data.

    The "room" look dims the scene's lit parts per camera itself (room.expose), so it returns no exposure (None)."""
    root = data_dir(config)
    if root is None:
        return {}, None
    table_z = config["table"]["height_m"] if table_height is None else table_height
    in_room = config.get("scene_look") == "room"
    parts = [config["cameras"], config["table"], config["box"], config["clutter"], config["texture_views"], table_z, VERSION]
    if in_room:
        parts += [config["room"], config["bottle"], ROOM_VERSION]
    key = hashlib.sha1(json.dumps(parts, sort_keys=True).encode()).hexdigest()[:10]
    folder = CACHE / key
    meta = folder / "meta.json"
    paths = lambda names: {s: {c: folder / f"{s}__{c}.png" for c in ROBOT_CAMERAS} for s in names}  # noqa: E731
    if meta.is_file():
        stored = json.loads(meta.read_text())
        return paths(stored["surfaces"]), stored["gains"]
    folder.mkdir(parents=True, exist_ok=True)

    model = build_model(config, config["task"]["bottle_positions"][0], config["box"]["nominal_pose"], None, table_z)
    data = mujoco.MjData(model)
    set_start(model, data, config, config["task"]["arm_seeds"])
    for body, pos in (("pick_bottle", [3.0, -3.0, 0.2]), (BOX, [3.0, 3.0, 0.2])):  # out of sight
        adr = model.joint(model.body(body).jntadr[0]).qposadr[0]
        data.qpos[adr:adr + 3] = pos
    mujoco.mj_forward(model, data)
    sizes = {n: tuple(c["size"]) for n, c in config["cameras"].items()}
    views = camera_views(model, data, sizes)
    images = _medians(root, config["room"]["build"]["episodes"] if in_room else None)
    gains = _exposure(images, views, config, table_z)
    exclude = _exclude(model, views, config, table_z)
    clutter = _clutter_masks(model, data, sizes, config, views)

    extras = _extra_views(model, data, config, root, table_z, sizes, gains)
    set_start(model, data, config, config["task"]["arm_seeds"])
    surfaces = {}

    def cut(surface, points, geoms, finish, hole=None, normal=None):  # finish(picture, seen, camera) completes it
        erode = np.ones((5, 5), np.uint8)  # an outline pixel mixes in what is behind the surface
        allowed = {n: cv2.erode(np.isin(views[n].seg, list(geoms)).astype(np.uint8), erode).astype(bool)
                   & ~exclude[n] & ~clutter[n] for n in ROBOT_CAMERAS}
        for camera in ROBOT_CAMERAS:  # in the camera's own brightness: others are scaled to it
            seen_as = {n: images[n] * (gains[camera] / gains[n]) for n in ROBOT_CAMERAS}
            order = [camera] + [n for n in ROBOT_CAMERAS if n != camera]
            picture, seen = sample(points, order, views, seen_as, allowed, normal)
            # what no start view shows, from later instants (the camera's own first)
            for key, (source, view, image, hidden) in sorted(extras.items(), key=lambda e: e[1][0] != camera):
                ok = {key: np.isin(view.seg, list(geoms)) & ~hidden}
                more, found = sample(points, [key], {key: view}, {key: image * (gains[camera] / gains[source])}, ok, normal)
                take = found & ~seen
                picture[take], seen = more[take], seen | take
            if hole is not None:
                seen &= ~hole
            picture = finish(picture, seen, camera)
            surfaces.setdefault(surface, {})[camera] = picture / gains[camera]  # the pipeline applies the gain again

    # the head sees this stretch of the near table well (the median takes the bottle out): the wood every table's holes are filled with
    wood_points = plane_points([[0.82, 0.38, table_z], [0.82, 0.12, table_z], [0.56, 0.12, table_z], [0.56, 0.38, table_z]], 156, 156)
    wood = {}
    for camera in ROBOT_CAMERAS:
        seen_as = {n: images[n] * (gains[camera] / gains[n]) for n in ROBOT_CAMERAS}
        wood[camera] = sample(wood_points, ["head_cam", "wrist_l_cam"], views, seen_as,
                              {n: ~exclude[n] for n in ROBOT_CAMERAS})[0]

    for name, outline in ({} if in_room else config["table"]["outlines"]).items():  # the room look cuts its own
        x0, x1, y0, y1 = table_bounds(outline)
        points = plane_points([[x1, y1, table_z], [x1, y0, table_z], [x0, y0, table_z], [x0, y1, table_z]],
                              int((y1 - y0) * 600), int((x1 - x0) * 600))
        # the box stood all over the near part of the right table in the demos, so the median keeps ghosts of its print
        hole = (points[..., 0] < GHOSTS_X) & (points[..., 1] < GHOSTS_Y)
        turn = 1 if name == "right" else 0  # its boards run towards the robot, the others' run across
        cut(f"table_{name}", points, _geoms(model, f"mesh_table_{name}"),
            lambda picture, seen, camera: fill_wood(picture, seen, np.rot90(wood[camera], turn)), hole,
            normal=np.array([0.0, 0.0, 1.0]))

    wall_tone = {}  # per camera: the colour of its far wall, for what no frame shows

    def far_wall(picture, seen, camera):
        """Unseen wall: a smooth continuation of what is seen, feathered, so no blocks or edges show."""
        height, width = seen.shape
        tone = wall_tone.setdefault(camera, np.median(picture[seen], axis=0) if seen.any() else np.full(3, 200.0))
        small = cv2.resize(np.where(seen[..., None], picture, tone).astype(np.float32), (width // 16, height // 16),
                           interpolation=cv2.INTER_AREA)
        soft = cv2.resize(cv2.GaussianBlur(small, (0, 0), 4), (width, height))
        weight = cv2.GaussianBlur(seen.astype(np.float32), (0, 0), 14)[..., None] * seen[..., None]
        return picture * weight + soft * (1 - weight)

    if not in_room:  # the room look has real surfaces instead of these flat pictures
        cut("backdrop", plane_points(backdrop_corners(config), 1600, 850), _geoms(model, "mesh_backdrop"), far_wall)
        for name, corners in room_walls(config).items():
            width, height = (600, 400) if name in ("wall_right", "wall_rear") else (1200, 1500 if name == "ceiling" else 900)
            cut(name, plane_points(corners, width, height), _geoms(model, f"mesh_{name}"), far_wall)

    if in_room:  # already in each camera's own colours
        cut_room = room_textures.cut(config, root, model, table_z, wood)
        return _write(folder, meta, {**_faces(config, root, views, table_z, gains), **cut_room}, None, paths)

    screen, _ = views["head_cam"].project(np.array(laptop_screen_corners(config["clutter"])))
    surfaces["laptop_screen"] = {c: warp_quad(images["head_cam"], screen, (320, 200)) for c in ROBOT_CAMERAS}
    base = config["clutter"]["laptop_base"]
    top = np.array([[*base[i], table_z + 0.016] for i in (3, 2, 1, 0)])
    pixels, _ = views["head_cam"].project(top)
    surfaces["laptop_top"] = {c: warp_quad(images["head_cam"], pixels, (300, 220)) for c in ROBOT_CAMERAS}
    surfaces.update(_faces(config, root, views, table_z, gains))
    return _write(folder, meta, surfaces, gains, paths)


def _faces(config, root, views, table_z, gains):
    """The box faces, brought to the head camera's brightness."""
    return {face: {c: picture / gains[source] for c, (picture, source) in per_camera.items()}
            for face, per_camera in _box_faces(config, root, views, table_z).items()}


def _write(folder, meta, surfaces, gains, paths):
    for surface, per_camera in surfaces.items():
        for camera, picture in per_camera.items():
            cv2.imwrite(str(folder / f"{surface}__{camera}.png"), np.clip(picture, 0, 255).astype(np.uint8))
    meta.write_text(json.dumps({"surfaces": sorted(surfaces), "gains": gains}))
    return paths(sorted(surfaces)), gains
