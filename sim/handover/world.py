"""Build the MuJoCo model of one episode from config data: robot, cameras, table, box, bottle, clutter.

`textures` maps a surface name to a PNG (textures.py makes them from real frames); a surface without one gets a plain
colour, so the model also builds without the real data.
"""
import math
import sys

import mujoco
import numpy as np

from handover import looks, room
from handover.config import HERE, SIM_DIR

sys.path.insert(0, str(SIM_DIR / "scripts"))
import scene_loader  # noqa: E402  (the shared workshop loader: torso alignment, welded base, gravity compensation)

ROBOT_CAMERAS = ("head_cam", "wrist_l_cam", "wrist_r_cam")
HEAD_GROUP = 4  # visual geoms of the head: hidden from head_cam, shown to the other cameras
ARM_JOINTS = {side: [f"arm_{side}_joint{i}" for i in range(1, 8)] for side in "lr"}
GRIPPER_JOINT = {side: f"gripper_{side}_joint1" for side in "lr"}
FINGERS = {side: ([f"gripper_{side}_r1", f"gripper_{side}_r2"], [f"gripper_{side}_l1", f"gripper_{side}_l2"]) for side in "lr"}
BOTTLE, BOX = "pick_bottle", "box"
STATE_NAMES = [name for side in "lr" for name in ARM_JOINTS[side] + [GRIPPER_JOINT[side]]]  # the real recorder's 16 columns


def view_option(camera):
    """The MjvOption of one camera: every camera but the head's own sees the head."""
    option = mujoco.MjvOption()
    option.geomgroup[HEAD_GROUP] = 0 if camera == "head_cam" else 1
    return option


def use_camera_pictures(model, camera):
    """Point every picture material at what `camera` saw (the overview uses the head's); with a room, set its exposure."""
    room.expose(model, camera)
    source = camera if camera in ROBOT_CAMERAS else ROBOT_CAMERAS[0]
    for i in range(model.nmat):
        name = model.mat(i).name
        if name.startswith("tex_"):
            model.mat_texid[i, mujoco.mjtTextureRole.mjTEXROLE_RGB] = model.texture(f"{name}__{source}").id


def quat_of(mat):
    """MuJoCo quaternion (w, x, y, z) of a rotation matrix."""
    quat = np.zeros(4)
    mujoco.mju_mat2Quat(quat, np.asarray(mat, float).reshape(9))
    return quat


def yaw_quat(yaw):
    return [math.cos(yaw / 2), 0, 0, math.sin(yaw / 2)]


class _Builder:
    """Adds geoms to the spec; textured surfaces become thin meshes with their own texture coordinates."""

    def __init__(self, spec, textures):
        self.spec, self.textures, self.count = spec, textures or {}, 0
        self.unlit = set()  # pictures that already hold their true brightness: drawn without the lights

    def material(self, surface, emission, gloss=(0.02, 0.1)):
        """Material showing textures[surface] (one picture per camera, the head's first); None without a picture."""
        paths = self.textures.get(surface)
        if paths is None:
            return None
        name = f"tex_{surface}"
        if not any(m.name == name for m in self.spec.materials):
            for camera, path in paths.items():
                self.spec.add_texture(name=f"{name}__{camera}", type=mujoco.mjtTexture.mjTEXTURE_2D, file=str(path))
            material = self.spec.add_material(name=name, emission=emission, specular=gloss[0], shininess=gloss[1])
            roles = [""] * mujoco.mjtTextureRole.mjNTEXROLE
            roles[mujoco.mjtTextureRole.mjTEXROLE_RGB] = f"{name}__{ROBOT_CAMERAS[0]}"
            material.textures = roles
        return name

    def quads(self, body, surface, verts, uvs, faces, rgba, emission=0.55, gloss=(0.02, 0.1), name=None):
        """A visual-only surface (no contacts, no mass): textured when there is a picture, else `rgba`."""
        self.count += 1
        mesh = f"mesh_{surface}_{self.count}"
        material = self.material(surface, 1.0 if surface in self.unlit else emission, gloss)
        kwargs = {"usertexcoord": np.ravel(uvs).tolist()} if material else {}
        self.spec.add_mesh(name=mesh, uservert=np.ravel(verts).tolist(), userface=np.ravel(faces).tolist(),
                           inertia=mujoco.mjtMeshInertia.mjMESH_INERTIA_SHELL, **kwargs)
        geom = body.add_geom(type=mujoco.mjtGeom.mjGEOM_MESH, meshname=mesh, contype=0, conaffinity=0, mass=0, group=1)
        if name:
            geom.name = name
        if material:
            geom.material = material
        else:
            geom.rgba = rgba

    def quad(self, body, surface, corners, rgba, emission=0.55, name=None):
        """corners: top-left, top-right, bottom-right, bottom-left as seen from the visible side."""
        self.quads(body, surface, corners, [0, 0, 1, 0, 1, 1, 0, 1], [0, 2, 1, 0, 3, 2], rgba, emission, name=name)

    def box(self, body, size, pos, rgba, quat=(1, 0, 0, 0), name=None, visual=False):
        geom = body.add_geom(type=mujoco.mjtGeom.mjGEOM_BOX, size=[s / 2 for s in size], pos=list(pos), quat=list(quat),
                             rgba=list(rgba))
        if name:
            geom.name = name
        if visual:
            geom.contype, geom.conaffinity, geom.mass = 0, 0, 0
        return geom

    def cylinder(self, body, radius, z0, z1, rgba, xy=(0, 0), visual=False, mass=0.0, name=None):
        geom = body.add_geom(type=mujoco.mjtGeom.mjGEOM_CYLINDER, size=[radius, (z1 - z0) / 2, 0],
                             pos=[xy[0], xy[1], (z0 + z1) / 2], rgba=list(rgba), mass=mass)
        if name:
            geom.name = name
        if visual:
            geom.contype, geom.conaffinity = 0, 0
        return geom


TABLE_GRID, TABLE_GLOSS = 40, (0.55, 0.75)  # triangles per fan side; specular, shininess (assumed, by eye)


def subdivide(verts, uvs, faces, n):
    """Every triangle cut into n*n: (vertices, texture coordinates, faces) covering the same surface."""
    out_v, out_uv, out_f = [], [], []
    for face in faces:
        a, b, c = verts[face]
        ta, tb, tc = uvs[face]
        index, base = {}, len(out_v)
        for i in range(n + 1):
            for j in range(n + 1 - i):
                index[i, j] = base + len(index)
                out_v.append(a + (b - a) * i / n + (c - a) * j / n)
                out_uv.append(ta + (tb - ta) * i / n + (tc - ta) * j / n)
        for i in range(n):
            for j in range(n - i):
                out_f.append([index[i, j], index[i + 1, j], index[i, j + 1]])
                if i + j < n - 1:
                    out_f.append([index[i + 1, j], index[i + 1, j + 1], index[i, j + 1]])
    return out_v, out_uv, out_f


def room_walls(cfg):
    """The other pictured surfaces of the room (no contacts), corners TL, TR, BR, BL as seen from inside."""
    x = cfg["clutter"]["wall_x_m"]
    return {"wall_left": [[-1.5, 3.2, 3.4], [x, 3.2, 3.4], [x, 3.2, 0.0], [-1.5, 3.2, 0.0]],
            "ceiling": [[x, 3.2, 3.4], [x, -3.2, 3.4], [-1.5, -3.2, 3.4], [-1.5, 3.2, 3.4]],
            "wall_right": [[x, -3.2, 3.4], [-1.5, -3.2, 3.4], [-1.5, -3.2, 0.0], [x, -3.2, 0.0]],
            "wall_rear": [[-1.5, -3.2, 3.4], [-1.5, 3.2, 3.4], [-1.5, 3.2, 0.0], [-1.5, -3.2, 0.0]]}


def table_bounds(outline):
    xs, ys = [p[0] for p in outline], [p[1] for p in outline]
    return min(xs), max(xs), min(ys), max(ys)


def _add_table(build, name, outline, height, thickness):
    spec, n = build.spec, len(outline)
    verts = [[x, y, z] for z in (height - thickness, height) for x, y in outline]
    spec.add_mesh(name=f"mesh_table_{name}", uservert=np.ravel(verts).tolist())  # convex hull: the collision shape
    body = spec.worldbody.add_body(name=f"table_{name}")
    body.add_geom(name=f"table_{name}", type=mujoco.mjtGeom.mjGEOM_MESH, meshname=f"mesh_table_{name}",
                  rgba=[0.42, 0.36, 0.30, 1])
    # the top picture: far edge (large x) is the picture's top, +y its left, as a robot sees the table
    x0, x1, y0, y1 = table_bounds(outline)
    top = [[x, y, height + 0.0004] for x, y in outline]
    uvs = [[(y1 - y) / (y1 - y0), (x1 - x) / (x1 - x0)] for x, y in outline]
    faces = [[0, i, i + 1] for i in range(1, n - 1)]
    area = sum(outline[i][0] * outline[(i + 1) % n][1] - outline[(i + 1) % n][0] * outline[i][1] for i in range(n))
    if area < 0:  # keep the face normal pointing up
        faces = [f[::-1] for f in faces]
    grid_top, grid_uvs, grid_faces = subdivide(np.array(top), np.array(uvs), faces, TABLE_GRID)
    build.quads(spec.worldbody, f"table_{name}", grid_top, grid_uvs, grid_faces, rgba=[0.62, 0.55, 0.47, 1], emission=0.16,
                gloss=TABLE_GLOSS, name=f"top_{name}")
    for side in (x0 + 0.04, x1 - 0.04):  # legs, visual only
        build.cylinder(spec.worldbody, 0.025, 0.0, height - thickness, [0.15, 0.13, 0.12, 1],
                       xy=(side, (y0 + y1) / 2), visual=True)


def box_face_corners(size):
    """Outer faces of the box in its own frame (origin: centre of the bottom): name -> TL, TR, BR, BL seen from outside."""
    hl, hw, h = size[0] / 2, size[1] / 2, size[2]
    return {
        "xp": [[hl, -hw, h], [hl, hw, h], [hl, hw, 0], [hl, -hw, 0]],
        "xn": [[-hl, hw, h], [-hl, -hw, h], [-hl, -hw, 0], [-hl, hw, 0]],
        "yp": [[hl, hw, h], [-hl, hw, h], [-hl, hw, 0], [hl, hw, 0]],
        "yn": [[-hl, -hw, h], [hl, -hw, h], [hl, -hw, 0], [-hl, -hw, 0]],
    }


def _add_box(build, cfg, table_z, pose):
    length, width, height = cfg["size_m"]
    wall, card = cfg["wall_m"], [0.88, 0.82, 0.66, 1]  # the pale inside of the carton, as the head camera shows it
    body = build.spec.worldbody.add_body(name=BOX, pos=[pose[0], pose[1], table_z + 0.001], quat=yaw_quat(pose[2]))
    body.add_freejoint()
    volume = length * width * wall + 2 * (length + width) * height * wall
    parts = [((length, width, wall), (0, 0, wall / 2)),
             ((wall, width, height), (length / 2 - wall / 2, 0, height / 2)),
             ((wall, width, height), (-length / 2 + wall / 2, 0, height / 2)),
             ((length - 2 * wall, wall, height), (0, width / 2 - wall / 2, height / 2)),
             ((length - 2 * wall, wall, height), (0, -width / 2 + wall / 2, height / 2))]
    for i, (size, pos) in enumerate(parts):
        geom = build.box(body, size, pos, card, name=f"box_part{i}")
        geom.mass = cfg["mass_kg"] * (size[0] * size[1] * size[2]) / volume
    for face, corners in box_face_corners(cfg["size_m"]).items():
        axis, sign = (0, 1) if face == "xp" else (0, -1) if face == "xn" else (1, 1) if face == "yp" else (1, -1)
        out = np.array(corners, float)
        out[:, axis] += sign * 0.0006  # just outside the collision wall
        build.quad(body, f"box_{face}", out, card, emission=0.52)


def _add_bottle(build, cfg, table_z, xy, shaped=False):
    """Green bottle with a cork cap: origin at the centre of its bottom. Returns the body spec."""
    body = build.spec.worldbody.add_body(name=BOTTLE, pos=[xy[0], xy[1], table_z + 0.001])
    body.add_freejoint()
    h, neck, cap = cfg["body_height_m"], cfg["neck_height_m"], cfg["cap_height_m"]
    green, glass, cork = [0.07, 0.52, 0.40, 1], [0.12, 0.28, 0.23, 1], [0.76, 0.52, 0.37, 1]
    main = build.cylinder(body, cfg["body_radius_m"], 0, h, green, mass=cfg["mass_kg"] * 0.9, name="bottle_body")
    top = build.cylinder(body, cfg["neck_radius_m"], h, h + neck, glass, mass=cfg["mass_kg"] * 0.03, name="bottle_neck")
    lid = build.cylinder(body, cfg["cap_radius_m"], h + neck, h + neck + cap, cork, mass=cfg["mass_kg"] * 0.07,
                         name="bottle_cap")
    for geom in (main, top, lid):
        geom.friction, geom.condim, geom.priority = cfg["friction"], 4, 1
    if shaped:  # the room look draws one pictured shape instead of the cylinders, ribs and ridges
        room.bottle_look(build, body, cfg)
        return body
    for k in range(24):  # the ribs round the cap
        angle = 2 * math.pi * k / 24
        build.cylinder(body, 0.0011, h + neck + 0.002, h + neck + cap - 0.002, [0.60, 0.40, 0.28, 1],
                       xy=(cfg["cap_radius_m"] * math.cos(angle), cfg["cap_radius_m"] * math.sin(angle)), visual=True)
    shown = cfg["shown_radius_m"]  # the sleeve as the cameras see it; the fingers close on the collision radius
    build.cylinder(body, shown, 0.001, h - 0.004, green, visual=True)
    for z in np.arange(0.012, h - 0.008, 0.014):  # the ridges of the sleeve
        build.cylinder(body, shown + 0.0003, z, z + 0.0015, [0.05, 0.44, 0.33, 1], visual=True)
    return body


def _add_cable(build, points, height, rgba):
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        build.spec.worldbody.add_geom(type=mujoco.mjtGeom.mjGEOM_CAPSULE, size=[0.004, 0, 0], rgba=rgba, contype=0,
                                      conaffinity=0, fromto=[x0, y0, height + 0.004, x1, y1, height + 0.004])


def laptop_screen_corners(cfg, shift=(0, 0, 0)):
    """TL, TR, BR, BL of the screen as the head camera sees it (measured at the configured table height)."""
    return [np.array(p, float) + [shift[0], shift[1], 0.0] for p in cfg["laptop_screen"]]


def _add_clutter(build, cfg, table_z, shift):
    """Static distractors; `shift` maps a name to (dx, dy, dyaw) of the randomised positions."""
    world = build.spec.worldbody

    def moved(name, points):
        dx, dy, _ = shift.get(name, (0, 0, 0))
        return [[p[0] + dx, p[1] + dy] for p in points]

    base = moved("laptop", cfg["laptop_base"])
    verts = [[x, y, z] for z in (table_z + 0.001, table_z + 0.016) for x, y in base]
    build.spec.add_mesh(name="mesh_laptop", uservert=np.ravel(verts).tolist())
    world.add_geom(name="laptop", type=mujoco.mjtGeom.mjGEOM_MESH, meshname="mesh_laptop", rgba=[0.09, 0.09, 0.10, 1])
    screen = laptop_screen_corners(cfg, shift.get("laptop", (0, 0, 0)))
    build.quad(world, "laptop_screen", screen, [0.05, 0.05, 0.07, 1], emission=0.6, name="face_laptop_screen")
    top = [[*base[i], table_z + 0.0165] for i in (3, 2, 1, 0)]  # keyboard: TL, TR, BR, BL as the head camera sees it
    build.quad(world, "laptop_top", top, [0.09, 0.09, 0.10, 1], emission=0.16, name="face_laptop_top")
    back = [p + np.array([0.0, 0.004, 0.0]) for p in screen]
    build.quad(world, "laptop_back", [back[1], back[0], back[3], back[2]], [0.07, 0.07, 0.08, 1])

    water = cfg["water_bottle"]
    (xy,), r, h = moved("water_bottle", [water["xy"]]), water["radius_m"], water["height_m"]
    for z0, z1, rad, rgba in ((0, h * 0.82, r, [0.80, 0.85, 0.90, 0.45]), (h * 0.3, h * 0.55, r * 1.02, [0.9, 0.9, 0.92, 1]),
                              (h * 0.82, h * 0.92, r * 0.5, [0.80, 0.85, 0.90, 0.6]), (h * 0.92, h, r * 0.55, [0.45, 0.25, 0.75, 1])):
        build.cylinder(world, rad, table_z + z0, table_z + z1, rgba, xy=xy, visual=True)

    for name, rgba in (("battery", [0.70, 0.52, 0.08, 1]), ("white_box", [0.78, 0.79, 0.82, 1])):
        item = cfg[name]
        (xy,), (sx, sy, sz) = moved(name, [item["xy"]]), item["size_m"]
        build.box(world, (sx, sy, sz), (*xy, table_z + sz / 2), rgba, quat=yaw_quat(item["yaw"] + shift.get(name, (0, 0, 0))[2]),
                  visual=True)
        if name == "battery":
            build.box(world, (sx * 1.02, sy * 0.7, sz * 0.5), (*xy, table_z + sz * 0.3), [0.05, 0.05, 0.05, 1],
                      quat=yaw_quat(item["yaw"]), visual=True)
    if not any(name.startswith("table_") for name in build.textures):  # the table pictures already show this cable
        _add_cable(build, moved("cable_black", cfg["cable_black"]), table_z, [0.04, 0.04, 0.04, 1])
    _add_cable(build, moved("cable_white", cfg["cable_white"]), table_z, [0.92, 0.92, 0.92, 1])


def backdrop_corners(cfg):
    """The far wall as a picture: what the cameras saw beyond the tables, on one vertical plane."""
    x = cfg["clutter"]["wall_x_m"]
    return [[x, 3.2, 3.4], [x, -3.2, 3.4], [x, -3.2, 0.0], [x, 3.2, 0.0]]


def _add_photo_surfaces(build, config):
    """The flat pictures of the "photo" look: the far wall with all that stood in front of it, the room's walls, chairs."""
    spec = build.spec
    build.quad(spec.worldbody, "backdrop", backdrop_corners(config), [0.80, 0.82, 0.85, 1], emission=0.58)
    for name, corners in room_walls(config).items():
        rgba, emission = ([0.80, 0.81, 0.82, 1], 0.66) if name == "ceiling" else ([0.80, 0.82, 0.86, 1], 0.6)
        build.quad(spec.worldbody, name, corners, rgba, emission=emission)
    for chair in config["clutter"]["chairs"]:
        if build.textures.get("backdrop") is None:  # with the real backdrop the chairs are already in the picture
            body = spec.worldbody.add_body(pos=[*chair["xy"], 0], quat=yaw_quat(chair["yaw"]))
            build.box(body, (0.46, 0.46, 0.06), (0, 0, 0.45), [0.12, 0.13, 0.15, 1], visual=True)
            build.box(body, (0.05, 0.46, 0.55), (-0.23, 0, 0.85), [0.12, 0.13, 0.15, 1], visual=True)


def _add_cameras(spec, cameras):
    for name, cam in cameras.items():
        width, height = cam["size"]
        if "body" in cam:
            rot = np.array(cam["rot_link"])  # camera link frame: x forward, y left, z up
            xyaxes = [*(-rot[:, 1]), *rot[:, 2]]  # a MuJoCo camera: x right, y up, looking along -z
            fovy = 2 * math.degrees(math.atan(height / 2 / cam["focal_px"]))
            spec.body(cam["body"]).add_camera(name=name, pos=cam["pos"], xyaxes=xyaxes, fovy=fovy)
        else:
            forward = np.subtract(cam["look_at"], cam["pos"])
            right = np.cross(forward, [0, 0, 1])
            up = np.cross(right, forward)
            xyaxes = [*(right / np.linalg.norm(right)), *(up / np.linalg.norm(up))]
            spec.worldbody.add_camera(name=name, pos=cam["pos"], xyaxes=xyaxes, fovy=cam["fovy"])


def build_model(config, bottle_xy, box_pose, textures=None, table_height=None, shift=None):
    """The compiled model of one episode: bottle standing at bottle_xy, box at box_pose (x, y, yaw)."""
    spec = mujoco.MjSpec.from_file(str(HERE / "scene.xml"))
    scene_loader._align_torso_to_urdf(spec)  # same torso and welded base as the workshop scenes of the SG2
    scene_loader._weld_base(spec)
    scene_loader._compensate_gravity(spec.body(scene_loader.ROBOT_ROOT_BODY))  # the real motors hold the arms' weight
    _add_cameras(spec, config["cameras"])
    build = _Builder(spec, textures)
    in_room = config.get("scene_look") == "room"
    if in_room:
        build.unlit = {"laptop_screen", "laptop_top"}
    table = config["table"]
    table_z = table["height_m"] if table_height is None else table_height
    for name, outline in table["outlines"].items():
        _add_table(build, name, outline, table_z, table["thickness_m"])
    _add_box(build, config["box"], table_z, box_pose)
    _add_bottle(build, config["bottle"], table_z, bottle_xy, shaped=in_room)
    _add_clutter(build, config["clutter"], table_z, shift or {})
    if in_room:
        room.add(build, config, table_z)
    else:
        _add_photo_surfaces(build, config)
    _add_finger_pads(spec, config["gripper"])
    looks.dress(spec)
    if in_room:
        room.repaint(spec, config)
    model = spec.compile()
    for i in range(model.ngeom):  # the head camera sits inside its own housing: it must not render the head
        if model.body(model.geom_bodyid[i]).name.startswith("head_link") and model.geom_group[i] == 2:
            model.geom_group[i] = HEAD_GROUP
    return model


def _add_finger_pads(spec, cfg):
    """A box on the flat inner face of each finger tip: the mesh contact alone gives one point and lets the bottle swing."""
    for side in "lr":
        for finger, sign in ((f"gripper_{side}_r2", 1), (f"gripper_{side}_l2", -1)):
            # in the finger's own frame (measured on the mesh): inner face at y = -sign * 3.5 mm, tip along +z
            spec.body(finger).add_geom(name=f"pad_{finger}", type=mujoco.mjtGeom.mjGEOM_BOX, size=[0.012, 0.0025, 0.02],
                                       pos=[0.0, -sign * 0.0012, 0.0205], rgba=looks.PAD_RGBA, friction=cfg["pad_friction"],
                                       condim=4, priority=2, mass=0.001)


def set_start(model, data, config, seeds):
    """Robot at the demos' start pose: body joints, arm seeds 'start', grippers open; actuators hold it."""
    pose = {k: config["robot"][k] for k in ("lift_joint", "head_joint1", "head_joint2")}
    for side, name in (("l", "left"), ("r", "right")):
        pose.update(dict(zip(ARM_JOINTS[side], seeds[name]["start"])))
        pose[GRIPPER_JOINT[side]] = config["gripper"]["open_rad"]
    for joint, value in pose.items():
        data.qpos[model.joint(joint).qposadr[0]] = value
        data.ctrl[model.actuator(joint).id] = value
    mujoco.mj_forward(model, data)
