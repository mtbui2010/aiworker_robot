"""The measured 3D room of the "room" look: walls, ceiling, chairs, the rest of the long table and the bottle's shape.

Everything here is visual only (no contacts, no mass). The flat pictured parts are a list of Surfaces built from config
"room"; room_textures.py cuts their pictures from the demos. Pictures carry their camera's true colours and are drawn
unlit; expose() dims everything else to each camera's exposure instead of dimming the whole frame.
"""
import math
from typing import NamedTuple

import mujoco
import numpy as np

# materials expose() leaves alone: their pictures already hold each camera's colours
PICTURE_PREFIXES = ("tex_room_", "tex_chair_", "tex_long_", "tex_bottle_", "tex_laptop_", "tex_table_")
BORDER_PX = 8  # each flat picture is framed by its own edge pixels, so smoothing never wraps to the far side
SKIN_BORDER = 0.1  # the same for the bottle's skin, as a fraction of its height at top and bottom
TABLE_EMISSION = 0.16  # world.py's table tops; lit on top of it, so they keep some room for the lamps' glare
HIDDEN_GROUP = 3  # collision geoms the cameras do not draw (the bottle's, replaced by its visual shape)
ARC = 5  # points per rounded corner of a chair back
ROUND = 48  # segments around the bottle


class Surface(NamedTuple):
    name: str
    corners: list      # TL, TR, BR, BL (world) of the picture's rectangle, seen from the visible side
    polygon: list      # convex outline in the rectangle's (u right, v down), clockwise in the picture
    px_per_m: float
    rgb: tuple         # colour without a picture


FULL = [(0, 0), (1, 0), (1, 1), (0, 1)]


def frame(config):
    """(a axis, b axis) of the room frame in world coordinates."""
    yaw = math.radians(config["room"]["walls"]["yaw_deg"])
    return np.array([math.cos(yaw), math.sin(yaw), 0.0]), np.array([-math.sin(yaw), math.cos(yaw), 0.0])


def point(config, a, b, z):
    u, w = frame(config)
    return a * u + b * w + np.array([0.0, 0.0, z])


def upright(config, a, b, yaw_deg, width, z0, z1):
    """Corners of a vertical rectangle at (a, b) facing yaw_deg (room frame), as someone in front of it sees it."""
    u, w = frame(config)
    yaw = math.radians(yaw_deg)
    facing = math.cos(yaw) * u + math.sin(yaw) * w
    right = np.cross([0.0, 0.0, 1.0], facing)  # the viewer's right hand side
    centre = point(config, a, b, 0.0)
    ends = [centre - right * width / 2, centre + right * width / 2]
    up = lambda p, z: p + [0.0, 0.0, z]  # noqa: E731
    return [up(ends[0], z1), up(ends[1], z1), up(ends[1], z0), up(ends[0], z0)]


def rounded(width, height, radius):
    """A rectangle with rounded top corners, as (u, v) clockwise from the top left."""
    ru, rv = radius / width, radius / height
    out = []
    for cu, start in ((ru, math.pi), (1 - ru, 1.5 * math.pi)):
        for k in range(ARC + 1):
            angle = start + k / ARC * math.pi / 2
            out.append((cu + ru * math.cos(angle), rv + rv * math.sin(angle)))
    return [*out, (1, 1), (0, 1)]


def ellipse(n=20):
    return [(0.5 - 0.5 * math.cos(2 * math.pi * k / n), 0.5 - 0.5 * math.sin(2 * math.pi * k / n)) for k in range(n)]


def wall_surfaces(config):
    walls = config["room"]["walls"]
    h, a0, a1, b0, b1 = (walls[k] for k in ("height_m", "back_a", "far_a", "right_b", "left_b"))
    p = lambda a, b, z: point(config, a, b, z)  # noqa: E731
    return [Surface("room_far", [p(a1, b1, h), p(a1, b0, h), p(a1, b0, 0), p(a1, b1, 0)], FULL, 150, (0.78, 0.79, 0.80)),
            Surface("room_back", [p(a0, b0, h), p(a0, b1, h), p(a0, b1, 0), p(a0, b0, 0)], FULL, 60, (0.25, 0.27, 0.28)),
            Surface("room_left", [p(a0, b1, h), p(a1, b1, h), p(a1, b1, 0), p(a0, b1, 0)], FULL, 110, (0.78, 0.79, 0.80)),
            Surface("room_right", [p(a1, b0, h), p(a0, b0, h), p(a0, b0, 0), p(a1, b0, 0)], FULL, 100, (0.75, 0.75, 0.74)),
            # seen from below: +a at the top of the picture, +b on the right
            Surface("room_ceiling", [p(a1, b0, h), p(a1, b1, h), p(a0, b1, h), p(a0, b0, h)], FULL, 100, (0.62, 0.64, 0.65))]


def chair_surfaces(config):
    out = []
    for i, chair in enumerate(config["room"]["chairs"]["items"]):
        bottom = chair.get("back_bottom_m", config["room"]["chairs"]["back_bottom_m"])
        height = chair["top"] - bottom
        corners = upright(config, chair["a"], chair["b"], chair["yaw_deg"], chair["width"], bottom, chair["top"])
        out.append(Surface(f"chair_{i}", corners, rounded(chair["width"], height, 0.07), 220, tuple(chair["colour"])))
        if "headrest" in chair:
            corners = upright(config, chair["a"], chair["b"], chair["yaw_deg"], 0.22, chair["headrest"] - 0.075, chair["headrest"])
            out.append(Surface(f"chair_{i}_head", corners, ellipse(), 220, tuple(chair["colour"])))
    return out


def table_outlines(config):
    """{name: world (x, y) outline} of the table parts beyond the near tables."""
    u, w = frame(config)
    return {name: [tuple((a * u + b * w)[:2]) for a, b in outline] for name, outline in config["room"]["tables"]["outlines"].items()}


def table_surfaces(config, table_z):
    out = []
    for name, outline in table_outlines(config).items():
        xs, ys = [p[0] for p in outline], [p[1] for p in outline]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        z = table_z + 0.0004
        corners = [np.array(p, float) for p in ((x1, y1, z), (x1, y0, z), (x0, y0, z), (x0, y1, z))]
        polygon = [((y1 - y) / (y1 - y0), (x1 - x) / (x1 - x0)) for x, y in outline]
        area = sum(polygon[i][0] * polygon[(i + 1) % 4][1] - polygon[(i + 1) % 4][0] * polygon[i][1] for i in range(4))
        out.append(Surface(name, corners, polygon if area > 0 else polygon[::-1], 110, (0.42, 0.33, 0.28)))
    return out


def surfaces(config, table_z):
    return wall_surfaces(config) + chair_surfaces(config) + table_surfaces(config, table_z)


def picture_size(surface):
    """(width, height) in pixels of a surface's picture, without its border."""
    tl, tr, _, bl = [np.array(c, float) for c in surface.corners]
    return tuple(max(int(np.linalg.norm(side) * surface.px_per_m), 8) for side in (tr - tl, bl - tl))


def mesh_of(surface):
    """(vertices, texture coordinates, faces) of a surface, its front towards the visible side."""
    tl, tr, _, bl = [np.array(c, float) for c in surface.corners]
    verts = [tl + u * (tr - tl) + v * (bl - tl) for u, v in surface.polygon]
    faces = [[0, i + 1, i] for i in range(1, len(verts) - 1)]
    width, height = picture_size(surface)
    uvs = [[(BORDER_PX + u * width) / (width + 2 * BORDER_PX), (BORDER_PX + v * height) / (height + 2 * BORDER_PX)]
           for u, v in surface.polygon]
    return verts, uvs, faces


def _chair_frame(build, config, chair):
    """Seat, armrests, column and five feet: plain solids in the chair's colour (the back is a picture)."""
    u, w = frame(config)
    yaw = math.radians(chair["yaw_deg"])
    facing = math.cos(yaw) * u + math.sin(yaw) * w
    heading = math.atan2(facing[1], facing[0])
    quat = [math.cos(heading / 2), 0, 0, math.sin(heading / 2)]
    seat_z = config["room"]["chairs"]["seat_height_m"]
    back = point(config, chair["a"], chair["b"], 0.0)
    world, colour, dark = build.spec.worldbody, [*chair["colour"], 1], [0.07, 0.07, 0.08, 1]
    place = lambda forward, side, z: back + forward * facing + side * np.cross([0, 0, 1], facing) + [0, 0, z]  # noqa: E731
    build.box(world, (0.46, chair["width"], 0.08), place(0.23, 0, seat_z), colour, quat=quat, visual=True)
    build.box(world, (0.025, chair["width"] * 0.8, 0.30), place(-0.03, 0, chair["top"] - 0.24), dark, quat=quat, visual=True)
    foot = place(0.23, 0, 0)
    build.cylinder(world, 0.03, 0.08, seat_z - 0.04, dark, xy=(foot[0], foot[1]), visual=True)
    for k in range(5):
        angle = heading + 2 * math.pi * k / 5
        end = [foot[0] + 0.30 * math.cos(angle), foot[1] + 0.30 * math.sin(angle), 0.05]
        world.add_geom(type=mujoco.mjtGeom.mjGEOM_CAPSULE, size=[0.022, 0, 0], rgba=dark, contype=0, conaffinity=0, mass=0,
                       fromto=[foot[0], foot[1], 0.09, *end])


def _table_part(build, config, name, outline, table_z):
    thickness = config["table"]["thickness_m"]
    verts = [[x, y, z] for z in (table_z - thickness, table_z) for x, y in outline]
    build.spec.add_mesh(name=f"mesh_{name}_slab", uservert=np.ravel(verts).tolist())
    build.spec.worldbody.add_geom(type=mujoco.mjtGeom.mjGEOM_MESH, meshname=f"mesh_{name}_slab", contype=0, conaffinity=0,
                                  mass=0, group=1, rgba=[0.20, 0.16, 0.14, 1])


def _lamps(spec, config):
    """The specular-only lamps stand where the ceiling shows lamps, so the table and the arms glint where they should."""
    walls = config["room"]["walls"]
    for light, (a, b) in zip(("lamp_a", "lamp_b"), walls["lamps"]):
        spec.light(light).pos = point(config, a, b, walls["height_m"] - 0.02)


def repaint(spec, config):
    """Lighten the robot's black paint to what the cameras record (call after looks.dress, which declares it)."""
    gain = config["room"]["robot_black_gain"]["value"]
    for name in ("robot_paint", "gripper_metal", "gripper_plate"):
        material = spec.material(name)
        material.rgba = [*(min(c * gain, 1.0) for c in material.rgba[:3]), material.rgba[3]]


def add(build, config, table_z):
    """Put the room into the model being built (`build` is world.py's builder)."""
    spec = build.spec
    for surface in surfaces(config, table_z):
        verts, uvs, faces = mesh_of(surface)
        build.quads(spec.worldbody, surface.name, verts, uvs, faces, [*surface.rgb, 1],
                    emission=1.0 if surface.name in build.textures else 0.55, gloss=(0.0, 0.1), name=surface.name)
    for name, outline in table_outlines(config).items():
        _table_part(build, config, name, outline, table_z)
    for chair in config["room"]["chairs"]["items"]:
        if chair.get("seat", True):  # the others are pictured down past the table: a bare foot would stand out
            _chair_frame(build, config, chair)
    _lamps(spec, config)
    spec.geom("floor").rgba = [*config["room"]["floor_rgb"], 1]
    spec.add_numeric(name="exposure_now", data=[1.0])
    for camera, gain in config["room"]["exposure"].items():
        if camera != "source":
            spec.add_numeric(name=f"exposure_{camera}", data=[gain])


def expose(model, camera):
    """Dim the lights and every material that is not a room picture to `camera`'s exposure. No-op without a room."""
    numbers = {model.numeric(i).name: i for i in range(model.nnumeric)}
    if "exposure_now" not in numbers:
        return
    now = model.numeric_data[model.numeric_adr[numbers["exposure_now"]]]
    index = numbers.get(f"exposure_{camera}")
    new = model.numeric_data[model.numeric_adr[index]] if index is not None else 1.0
    factor = new / now
    model.light_diffuse[:] *= factor
    model.vis.headlight.ambient[:] *= factor
    for i in range(model.nmat):
        if not model.mat(i).name.startswith(PICTURE_PREFIXES):
            model.mat_emission[i] *= factor
    model.numeric_data[model.numeric_adr[numbers["exposure_now"]]] = new


def bottle_profile(cfg):
    """[(height above the bottom, radius)] of the bottle's outline, bottom to top."""
    body, neck, cap = cfg["body_height_m"], cfg["neck_height_m"], cfg["cap_height_m"]
    radius, neck_r, cap_r = cfg["shown_radius_m"], cfg["neck_radius_m"], cfg["cap_radius_m"]
    return [(0.0, radius * 0.88), (0.006, radius), (body - 0.004, radius), (body, neck_r), (body + neck, neck_r),
            (body + neck, cap_r), (body + neck + cap - 0.002, cap_r), (body + neck + cap, cap_r * 0.9)]


def revolve(profile, segments=ROUND):
    """(vertices, texture coordinates, faces) of the profile turned around z, with a flat lid; u round, v from the top."""
    top = profile[-1][0]
    verts, uvs, faces = [], [], []
    for height, radius in profile:
        for k in range(segments + 1):
            angle = 2 * math.pi * k / segments
            verts.append([radius * math.cos(angle), radius * math.sin(angle), height])
            uvs.append([k / segments, SKIN_BORDER + (1 - 2 * SKIN_BORDER) * (1 - height / top)])
    step = segments + 1
    for i in range(len(profile) - 1):
        for k in range(segments):
            low, high = i * step + k, (i + 1) * step + k
            faces += [[low, low + 1, high + 1], [low, high + 1, high]]
    centre = len(verts)
    verts.append([0, 0, top])
    uvs.append([0.5, SKIN_BORDER / 2])
    rim = (len(profile) - 1) * step
    faces += [[centre, rim + k, rim + k + 1] for k in range(segments)]
    return verts, uvs, faces


def bottle_look(build, body, cfg):
    """Draw the bottle as one glossy shape with its picture; the collision cylinders stay and are not drawn."""
    for geom in body.geoms:
        geom.group = HIDDEN_GROUP
    verts, uvs, faces = revolve(bottle_profile(cfg))
    build.quads(body, "bottle_skin", verts, uvs, faces, [0.05, 0.40, 0.30, 1],
                emission=1.0 if "bottle_skin" in build.textures else 0.3, gloss=(0.0, 0.1), name="bottle_skin")


def table_light(model, gain):
    """How bright a lit table top comes out at one camera's exposure: the share of its picture's colour (at most 1)."""
    normal = np.array([0.0, 0.0, 1.0])
    lit = float(model.vis.headlight.ambient[0])
    for i in range(model.nlight):
        direction = model.light_dir[i] / np.linalg.norm(model.light_dir[i])
        lit += float(model.light_diffuse[i, 0]) * max(float(-direction @ normal), 0.0)
    return min(TABLE_EMISSION + gain * lit, 1.0)
