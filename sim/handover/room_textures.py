"""Cut the pictures of the room's surfaces from the demos, each from the frames that see it best.

Every wall, chair back and table part is a flat surface (room.py), so each of its texels is a known world point: it is
looked up in every calibrated frame where the segmentation render shows that surface there (nothing modelled in front,
no robot), and the best views are blended (room_project.combine). One picture per camera, in that camera's colours: its
own frames first, the others' for what it never saw. The ceiling's unseen part is its own tile, repeated; the bottle's
skin is unwrapped from the frames of the left wrist on its way to the grasp.
"""
import cv2
import mujoco
import numpy as np

from handover import replay, room, room_objects, room_project, room_views
from handover.room_views import STREAM
from handover.world import laptop_screen_corners, table_bounds, yaw_quat

CAMERAS = ("head_cam", "wrist_l_cam", "wrist_r_cam")
REFERENCE = "wrist_l_cam"  # colour ratios are taken against this camera
# smallest sine of the viewing angle: a table seen from across the room is grazing, a wall need not be
MIN_INCIDENCE = {"long_": 0.07, "table_": 0.07, "chair_": 0.25, "room_ceiling": 0.12, "laptop_": 0.25}
# a surface's outline pixels mix in what is around it, and the model is off by a few; small surfaces can spare less
OUTLINE_PX = {"room_": 7, "chair_": 5, "long_": 5, "table_": 3, "laptop_": 3}
CLUTTER_GROW_PX = 5  # the same round the modelled things standing on the tables
FEATHER_PX = 12  # the join between a camera's own texels and another camera's
MIN_SHARED = 400  # texels two cameras must share for a surface to have its own colour ratio
BOTTLE_EPISODES = 8  # static bottles the skin is taken from
CAP_RIBS, RIB_DEPTH = 56, 0.16  # ribs round the cap (counted on a close-up, roughly) and how much they shade
SKIN_SIZE = (180, 160)  # half turn (columns) and height (rows) of the bottle's skin


def build_views(rig, root, config):
    """The calibrated frames of the build demos, without the declared skips; plus the head's first frame of the demos
    whose box pose is known (the median head frame keeps a ghost of the box)."""
    build = config["room"]["build"]
    views = room_views.collect(rig, root, build["episodes"], step=8, apart_m=0.05, apart_deg=5.0)
    skip = build["skip"]
    views = [v for v in views if not any(v.episode == e and v.camera == c and v.index >= i for e, c, i in skip)]
    for episode in box_poses(config):
        demo = replay.Demo(root / episode)
        head = room_views.head_view(rig, root, [episode])
        head.episode = episode
        head.mask = rig.robot_mask(demo, 0.0, "head_cam") | room_views.bottle_blob(head.image)
        views.append(head)
    return views


def box_poses(config):
    """{episode: start pose of the box} of the build demos where it is known."""
    build = config["room"]["build"]["episodes"]
    return {e: p for e, p in config["box"]["calibration_poses"].items() if e in build}


def box_region(config, points):
    """True for world points some box pose of the demos may cover (seen from above)."""
    reach = np.hypot(*config["box"]["size_m"][:2]) / 2
    (x0, x1), (y0, y1) = config["box"]["pose_range"]["x"], config["box"]["pose_range"]["y"]
    x, y = points[..., 0], points[..., 1]
    return (x > x0 - reach) & (x < x1 + reach) & (y > y0 - reach) & (y < y1 + reach)


def segmentations(rig, root, views, config, table_z):
    poses, out = box_poses(config), []
    for view in views:
        episode = view.episode if view.episode != "median" else config["room"]["build"]["episodes"][0]
        pose = poses.get(view.episode)
        box = ([pose[0], pose[1], table_z + 0.001], yaw_quat(pose[2])) if pose else None
        out.append(rig.segment(replay.Demo(root / episode), view.t, view.camera, box=box))
    return out


def flat_extras(config, table_z):
    """The near table tops and the laptop's two faces as surfaces, with the geom that shows each."""
    out = []
    for name, outline in config["table"]["outlines"].items():
        x0, x1, y0, y1 = table_bounds(outline)
        corners = [[x1, y1, table_z], [x1, y0, table_z], [x0, y0, table_z], [x0, y1, table_z]]
        out.append((room.Surface(f"table_{name}", corners, room.FULL, 320, (0.62, 0.55, 0.47)), f"top_{name}"))
    screen = laptop_screen_corners(config["clutter"])
    top = [[*config["clutter"]["laptop_base"][i], table_z + 0.0165] for i in (3, 2, 1, 0)]
    out.append((room.Surface("laptop_screen", screen, room.FULL, 600, (0.05, 0.05, 0.07)), "face_laptop_screen"))
    out.append((room.Surface("laptop_top", top, room.FULL, 600, (0.09, 0.09, 0.10)), "face_laptop_top"))
    return out


def flat_geoms(model):
    """Things that lie flat on a table (the dark cable): their pixels belong to the table's picture."""
    return [g for g in range(model.ngeom)
            if model.geom_type[g] == mujoco.mjtGeom.mjGEOM_CAPSULE and model.geom_bodyid[g] == 0
            and model.geom_contype[g] == 0 and 0.7 < model.geom_pos[g][2] < 1.0 and model.geom_rgba[g][:3].max() < 0.2]


def clutter_geoms(model):
    """The small things standing on the tables: their real outlines differ a little from the modelled ones. The dark
    cable stays: it lies flat and belongs in the table's picture."""
    out, flat = [], set(flat_geoms(model))
    for g in range(model.ngeom):
        on_table = model.geom_bodyid[g] == 0 and model.geom_contype[g] == 0 and 0.7 < model.geom_pos[g][2] < 1.0
        dark_cable = g in flat
        solid = model.geom_type[g] in (mujoco.mjtGeom.mjGEOM_CAPSULE, mujoco.mjtGeom.mjGEOM_CYLINDER, mujoco.mjtGeom.mjGEOM_BOX)
        if model.geom(g).name.startswith(("laptop", "face_laptop")) or (on_table and solid and not dark_cable):
            out.append(g)
    return out


def gather(surface, geom, views, segs, images, config, clutter=(), flat=()):
    """{camera: (picture, seen)} of one surface."""
    points = room_project.texel_points(surface.corners, *room.picture_size(surface))
    hidden = box_region(config, points) if surface.name.startswith("table_") else None
    known = box_poses(config)
    normal = room_project.normal_of(surface.corners)
    limit = next((v for k, v in MIN_INCIDENCE.items() if surface.name.startswith(k)), room_project.MIN_INCIDENCE)
    out = {}
    for camera in CAMERAS:
        samples = []
        for view, seg, image in zip(views, segs, images):
            shown = seg == geom
            if view.camera != camera or shown.sum() < 30:
                continue
            if surface.name.startswith("table_"):
                shown |= np.isin(seg, flat)
            outline = next(v for k, v in OUTLINE_PX.items() if surface.name.startswith(k))
            allowed = cv2.erode(shown.astype(np.uint8), np.ones((outline,) * 2, np.uint8)).astype(bool)
            allowed &= ~view.mask
            if clutter and not surface.name.startswith("laptop"):
                near = cv2.dilate(np.isin(seg, clutter).astype(np.uint8), np.ones((CLUTTER_GROW_PX,) * 2, np.uint8))
                allowed &= near == 0
            colours, valid, quality = room_project.sample_view(view, image, allowed, points, normal, limit)
            if hidden is not None and view.episode not in known:  # the box may stand there in this view's demo
                valid, quality = valid & ~hidden, np.where(hidden, 0, quality).astype(np.float32)
            samples.append((colours, valid, quality))
        if samples:
            out[camera] = room_project.combine(samples)
    return out


def colour_ratios(found):
    """{camera: BGR factor of its colours against REFERENCE} from the texels both see."""
    pairs = {camera: ([], []) for camera in CAMERAS}
    for cameras in found.values():
        if REFERENCE not in cameras:
            continue
        base, base_seen = cameras[REFERENCE]
        for camera, (picture, seen) in cameras.items():
            both = seen & base_seen
            both &= (base.max(-1) < 240) & (picture.max(-1) < 240)  # clipped lamps say nothing about exposure
            if both.sum() > 200:
                pairs[camera][0].append(picture[both])
                pairs[camera][1].append(base[both])
    return {camera: (np.median(np.concatenate(a), 0) / np.median(np.concatenate(b), 0) if a else np.ones(3))
            for camera, (a, b) in pairs.items()}


def local_ratios(found, ratios):
    """The ratios of one surface: a camera's colours against the reference where both see this surface, else `ratios`.

    One factor per camera is not enough: the cameras' tone curves differ, so white walls and brown wood do too."""
    out = dict(ratios)
    if REFERENCE not in found:
        return out
    base, base_seen = found[REFERENCE]
    for camera, (picture, seen) in found.items():
        both = seen & base_seen & (base.max(-1) < 240) & (picture.max(-1) < 240)
        if camera != REFERENCE and both.sum() > MIN_SHARED:
            out[camera] = np.clip(np.median(picture[both] / np.maximum(base[both], 8.0), axis=0), 0.6, 2.0)
    return out


def per_camera(found, ratios, fallback_bgr):
    """{camera: (picture, seen)}: its own views first, then the others' in its colours, joined softly."""
    ratios = local_ratios(found, ratios)
    out = {}
    for camera in CAMERAS:
        picture, seen = None, None
        for other in [camera] + [c for c in CAMERAS if c != camera]:
            if other not in found:
                continue
            more, got = found[other]
            more = (more * (ratios[camera] / ratios[other])).astype(np.float32)
            if picture is None:
                picture, seen = np.where(got[..., None], more, 0).astype(np.float32), got.copy()
                continue
            take = got & ~seen
            picture[take] = more[take]
            if other != camera and camera in found and seen.any():  # fade the camera's own texels into the other's
                inside = cv2.distanceTransform(np.uint8(seen), cv2.DIST_L2, 3)
                weight = np.clip(inside / FEATHER_PX, 0, 1)[..., None]
                join = seen & got
                picture[join] = (picture * weight + more * (1 - weight))[join]
            seen = seen | take
        if picture is None:
            shape = next(iter(found.values()))[1].shape if found else (8, 8)
            picture, seen = np.full((*shape, 3), fallback_bgr, np.float32), np.zeros(shape, bool)
        out[camera] = (picture, seen)
    return out


def tile_pattern(picture, seen, px_per_m, nominal_m):
    """Repeat the typical tile of a gridded ceiling over the whole picture (rows and columns are the grid's axes).

    The pitch of each axis is the one near `nominal_m` whose folded median tile is sharpest."""
    grey = picture.mean(-1)
    flat = grey - cv2.GaussianBlur(grey, (0, 0), 0.3 * nominal_m * px_per_m)
    inner = cv2.erode(seen.astype(np.uint8), np.ones((9, 9), np.uint8)).astype(bool)
    rows, cols = np.nonzero(inner)
    values = np.clip(flat[rows, cols], -30, 30)
    pitches = []
    for coordinate in (rows, cols):
        scores = []
        for pitch in np.arange(0.95, 1.05, 0.002) * nominal_m * px_per_m:
            bins = ((coordinate % pitch) / pitch * 40).astype(int)
            total, count = np.bincount(bins, values, 40), np.bincount(bins, minlength=40)
            scores.append((np.var(total / np.maximum(count, 1)), pitch))
        pitches.append(max(scores)[1])
    size = 40
    cell = lambda r, c: ((r % pitches[0]) / pitches[0] * size).astype(int) * size + ((c % pitches[1]) / pitches[1] * size).astype(int)  # noqa: E731
    key = cell(rows, cols)
    order = np.argsort(key, kind="stable")
    starts = np.searchsorted(key[order], np.arange(size * size + 1))
    typical = np.median(picture[inner], axis=0)
    tile = np.tile(typical, (size * size, 1))
    level = cv2.GaussianBlur(picture, (0, 0), 0.6 * nominal_m * px_per_m)[rows, cols]
    detail = picture[rows, cols] - level
    for k in range(size * size):
        chosen = order[starts[k]:starts[k + 1]]
        if len(chosen):
            tile[k] = typical + np.median(detail[chosen], axis=0)
    all_rows, all_cols = np.indices(seen.shape)
    return tile[cell(all_rows, all_cols)].astype(np.float32)


def finish(surface, picture, seen, config):
    """Fill what no frame shows: the ceiling with its own tiles, everything else smoothly from around."""
    fallback = np.float32(surface.rgb[::-1]) * 255
    if not seen.any():
        return np.full_like(picture, fallback)
    if surface.name == "room_ceiling" and seen.sum() > 2000:
        tiles = tile_pattern(picture, seen, surface.px_per_m, config["room"]["walls"]["tile_m"])
        # the ceiling's light falls off slowly: take the brightness trend of the seen part into the tiles
        trend = room_project.fill_unseen(cv2.GaussianBlur(picture, (0, 0), 3), seen)
        trend = cv2.GaussianBlur(trend, (0, 0), 45)
        tiles = tiles * np.clip(trend / np.maximum(np.median(picture[seen], axis=0), 1), 0.75, 1.2)
        soft = np.clip(cv2.GaussianBlur(seen.astype(np.float32), (0, 0), 8) * 2 - 1, 0, 1)[..., None] * seen[..., None]
        return (picture * soft + tiles * (1 - soft)).astype(np.float32)
    return room_project.fill_unseen(picture, seen)


def green_of(images):
    """Median BGR of the bottle's green over some frames, or None when too little of it shows."""
    pixels = []
    for image in images:
        hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
        pixels.append(image[cv2.inRange(hsv, (65, 110, 15), (100, 255, 255)) > 0])
    pixels = np.concatenate(pixels) if pixels else np.zeros((0, 3))
    return np.median(pixels, axis=0).astype(np.float32) if len(pixels) > 500 else None


def bottle_colours(root, config):
    """{camera: BGR of the green sleeve as that camera records it}: head at the start, the wrists while holding it.

    Each camera's white balance renders this saturated green its own way; the walls' ratio would turn it grey."""
    frames = {camera: [] for camera in CAMERAS}
    for episode in config["room"]["build"]["episodes"]:
        demo = replay.Demo(root / episode)
        if demo.t_left_grasp is None:
            continue
        for camera, t in (("head_cam", 0.0), ("wrist_l_cam", demo.t_left_grasp + 1.0),
                          ("wrist_r_cam", demo.t_left_grasp + 9.0)):
            frames[camera].append(cv2.imread(str(demo.frame_path(STREAM[camera], t))))
    return {camera: green_of(images) for camera, images in frames.items()}


def standing_pictures(surface, config, table_z, pictures, views):
    """A chair drawn down past the table (no seat solid): the head camera never moves, so its own frame goes on the
    picture as it is (what stands in front is drawn in front again); the wrists get the chair's colour below the table."""
    points = room_project.texel_points(surface.corners, *room.picture_size(surface))
    normal = room_project.normal_of(surface.corners)
    head = next(v for v in views if v.camera == "head_cam" and v.episode == "median")
    colours, valid, _ = room_project.sample_view(head, head.image.astype(np.float32), ~head.mask, points, normal, 0.05)
    low = points[..., 2] < table_z
    out = {}
    for camera, picture in pictures.items():
        picture = picture.copy()
        if camera == "head_cam":
            picture[valid] = colours[valid]
        else:
            picture[low] = np.float32(surface.rgb[::-1]) * 255
        out[camera] = picture
    return out


def textures_fill(picture, seen, patch):
    """textures.fill_wood, imported when used: textures.py imports this module."""
    from handover.textures import fill_wood

    return fill_wood(picture, seen, patch)


def bottle_skin(rig, root, config, table_z):
    """The bottle's surface unwrapped from the static bottles of the build demos: (picture, seen) in REFERENCE colours."""
    profile = room.bottle_profile(config["bottle"])
    heights, radii = np.array([p[0] for p in profile]), np.array([p[1] for p in profile])
    columns, rows = SKIN_SIZE
    h = heights[-1] * (1 - (np.arange(rows) + 0.5) / rows)
    radius = np.interp(h, heights, radii)
    turn = np.radians((np.arange(columns) + 0.5) / columns * 180 - 90)
    samples, browns, used = [], [], 0
    for episode in config["room"]["build"]["episodes"]:
        demo = replay.Demo(root / episode)
        if used >= BOTTLE_EPISODES or demo.t_left_grasp is None:
            continue
        views = room_objects.bottle_views(rig, demo, episode, config)
        if len(views) < 4:
            continue
        pos, rot = rig.pose(demo, demo.t_left_grasp + 0.2, "wrist_l_cam")
        grasp = np.array(config["task"]["grasp_point_link7"])
        start = replay.bottle_pose(rig.model, rig.data, demo, 0.0, grasp, table_z)[0][:2]
        fit, rms = room_objects.fit_bottle(views, start, table_z)
        if rms > 2.0:  # a fit this far off would smear the table into the skin
            continue
        used += 1
        for view, _ in views[-3:]:  # the nearest looks
            outline = room_objects.cap_outline(cv2, np, view, fit[:2], fit[2], fit[3], table_z)
            if outline is not None:
                inside = np.zeros(view.size[::-1], np.uint8)
                cv2.fillPoly(inside, [outline.astype(np.int32)], 1)
                hsv = cv2.cvtColor(view.image, cv2.COLOR_BGR2HSV)
                saturated = cv2.inRange(hsv, (0, 110, 40), (18, 255, 255)) > 0
                browns.append(view.image[saturated & (cv2.erode(inside, np.ones((5, 5), np.uint8)) > 0)])
            facing = np.arctan2(view.pos[1] - fit[1], view.pos[0] - fit[0])
            angle = facing + turn
            points = np.stack([fit[0] + radius[:, None] * np.cos(angle), fit[1] + radius[:, None] * np.sin(angle),
                               np.broadcast_to(table_z + h[:, None], (rows, columns))], -1)
            normals = np.stack([np.cos(angle), np.sin(angle), np.zeros(columns)], -1)
            image = view.image.astype(np.float32)
            colours, inside, _ = room_project.sample_view(view, image, np.ones(image.shape[:2], bool), points,
                                                          np.array([np.cos(facing), np.sin(facing), 0.0]), -1.0)
            weight = np.where(inside, np.clip(normals @ [np.cos(facing), np.sin(facing), 0.0], 0, 1), 0)
            samples.append((colours, weight > 0.25, weight.astype(np.float32)))
    if not samples:
        return None
    picture, seen = room_project.combine(samples, top=9, reject=40.0)
    cap_pixels = np.concatenate(browns) if browns else np.zeros((0, 3))
    brown = np.median(cap_pixels, axis=0) if len(cap_pixels) > 100 else np.array([40.0, 60.0, 120.0])
    return room_project.fill_unseen(picture, seen), brown.astype(np.float32), used


def paint_cap(half, brown, cfg):
    """The cap's rows as its plain measured brown with ribs: projected, their edges smear into a dull band."""
    top = room.bottle_profile(cfg)[-1][0]
    rows = int(round(len(half) * cfg["cap_height_m"] / top))
    turn = (np.arange(half.shape[1]) + 0.5) / half.shape[1] * 180 - 90
    light = 0.75 + 0.35 * np.cos(np.radians(turn))  # brighter facing the looker, as the sleeve is
    ribs = 1 + RIB_DEPTH * np.sign(np.sin(np.radians(turn) * CAP_RIBS))
    out = half.copy()
    out[:rows] = brown[None, None] * (light * ribs)[None, :, None]
    out[:max(rows // 6, 1)] = brown * 1.1  # the smooth lid rim
    return out.astype(np.float32)


def recolour(half, green, cfg):
    """The half skin in one camera's colours: the sleeve takes that camera's green, the neck and cap its brightness
    only (a per-channel factor made for green would turn the brown cap pink)."""
    if green is None:
        return half
    profile = room.bottle_profile(cfg)
    above = int(len(half) * (1 - cfg["body_height_m"] / profile[-1][0]))  # rows of neck and cap, at the top
    sleeve = np.median(half[len(half) // 3:].reshape(-1, 3), axis=0)
    brightness = float(np.clip(green.mean() / max(float(sleeve.mean()), 4.0), 0.6, 1.6))
    out = half * brightness
    out[above:] = half[above:] * np.clip(green / np.maximum(sleeve, 4.0), 0.5, 1.8).astype(np.float32)
    return out.astype(np.float32)


def skin_of(half):
    """A full turn from the half a camera sees: the back mirrors the front. The top rows are the lid's plain colour."""
    full = np.concatenate([half, half[:, ::-1]], axis=1)
    lid = np.median(full[2:int(0.06 * len(full))].reshape(-1, 3), axis=0)
    full[:3] = lid
    border = round(len(full) * room.SKIN_BORDER / (1 - 2 * room.SKIN_BORDER))
    return cv2.copyMakeBorder(full.astype(np.float32), border, border, 0, 0, cv2.BORDER_REPLICATE)


def cut(config, root, model, table_z, wood):
    """{surface name: {camera: BGR float picture}} of every room surface, table top, laptop face and the bottle.

    `wood` {camera: clean patch of a near table} fills what no frame shows of the table tops."""
    rig = room_views.Rig(model, config)
    views = build_views(rig, root, config)
    segs = segmentations(rig, root, views, config, table_z)
    images = [v.image.astype(np.float32) for v in views]
    walls = room.surfaces(config, table_z)
    flats = [(s, s.name) for s in walls] + flat_extras(config, table_z)
    clutter, flat = clutter_geoms(model), flat_geoms(model)
    found = {s.name: gather(s, model.geom(geom).id, views, segs, images, config, clutter, flat) for s, geom in flats}
    ratios = colour_ratios({s.name: found[s.name] for s in walls})
    exposure = config["room"]["exposure"]
    seatless = {f"chair_{i}" for i, c in enumerate(config["room"]["chairs"]["items"]) if not c.get("seat", True)}
    out = {}
    for surface, _ in flats:
        fallback = np.float32(surface.rgb[::-1]) * 255
        pictures = per_camera(found[surface.name], ratios, fallback)
        if surface.name in seatless:
            done = {c: finish(surface, picture, seen, config) for c, (picture, seen) in pictures.items()}
            done = standing_pictures(surface, config, table_z, done, views)
            pictures = {c: (picture, np.ones(picture.shape[:2], bool)) for c, picture in done.items()}
        for camera, (picture, seen) in pictures.items():
            if surface.name.startswith("table_"):
                patch = np.rot90(wood[camera], int(surface.name == "table_right"))  # its boards run towards the robot
                picture = textures_fill(picture, seen, patch) / room.table_light(model, exposure[camera])
            else:
                picture = finish(surface, picture, seen, config)
            if not surface.name.startswith(("table_", "laptop")):
                picture = cv2.copyMakeBorder(picture, *(room.BORDER_PX,) * 4, cv2.BORDER_REPLICATE)
            out.setdefault(surface.name, {})[camera] = picture
    skin = bottle_skin(rig, root, config, table_z)
    if skin is not None:
        half, green = paint_cap(skin[0], skin[1], config["bottle"]), bottle_colours(root, config)
        for camera in CAMERAS:
            out.setdefault("bottle_skin", {})[camera] = skin_of(recolour(half, green[camera], config["bottle"]))
    rig.close()
    return out
