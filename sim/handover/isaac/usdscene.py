"""Bundle (export.py) + looks.json -> one USD stage: geoms, materials with their pictures, lights, the robot's cameras.

Each geom is an Xform (/World/geoms/g<index>) that render.py moves frame by frame; the shape hangs under it. A pictured
material starts with the head camera's picture; render.py swaps in the picture of the camera it is rendering.

  python sim/handover/isaac/usdscene.py BUNDLE_DIR [--looks looks.json]     writes BUNDLE_DIR/scene.usdc

Needs pxr (usd-core or Isaac's python) and numpy; no Isaac app, no GPU.
"""
import argparse
import json
import math
import re
import sys
from pathlib import Path

import numpy as np
from pxr import Gf, Sdf, Usd, UsdGeom, UsdLux, UsdShade, Vt

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))  # also loaded by render.py inside Isaac, without a package
import lookfile  # noqa: E402
import shapes  # noqa: E402

FOCAL_MM = 18.0  # any value: only its ratio to the apertures sets the view
CREASE_DEG = 35.0  # faces meeting at a wider angle keep a sharp edge


def apertures(size, fovy_deg, focal=FOCAL_MM):
    """(horizontal, vertical) aperture of a pinhole camera with square pixels, in the units of `focal`."""
    width, height = size
    vertical = 2 * focal * math.tan(math.radians(fovy_deg) / 2)
    return vertical * width / height, vertical


def rule_for(rules, name, geom=""):
    """The rule of one geom: the one naming it ('geom'), else the first whose 'match' starts the material name."""
    for rule in rules:
        if geom and rule.get("geom") == geom:
            return rule
    for rule in rules:
        if "match" in rule and (name or "plain").startswith(rule["match"]):
            return rule
    return next(r for r in rules if r.get("match") == "plain")


def srgb_to_linear(colour):
    """MuJoCo colours are what appears on screen; USD shader inputs are linear."""
    return [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in colour]


def prim_name(text):
    return re.sub(r"[^A-Za-z0-9_]", "_", text)


def material_key(geom, rule=None):
    """One USD material per (MuJoCo material, colour, own rule): plain geoms differ only by their colour."""
    rgba = "_".join(f"{int(round(v * 255)):02x}" for v in geom["rgba"])
    name = geom["material"] or "plain"
    own = f"_{rule['geom']}" if rule and "geom" in rule else ""
    return prim_name(name if name.startswith("tex_") else f"{name}_{rgba}{own}")


def _texture(stage, path, name, file, scale, reader):
    node = UsdShade.Shader.Define(stage, f"{path}/{name}")
    node.CreateIdAttr("UsdUVTexture")
    node.CreateInput("file", Sdf.ValueTypeNames.Asset).Set(Sdf.AssetPath(file))
    node.CreateInput("sourceColorSpace", Sdf.ValueTypeNames.Token).Set("sRGB")
    node.CreateInput("wrapS", Sdf.ValueTypeNames.Token).Set("clamp")
    node.CreateInput("wrapT", Sdf.ValueTypeNames.Token).Set("clamp")
    node.CreateInput("scale", Sdf.ValueTypeNames.Float4).Set(Gf.Vec4f(*scale, 1.0))
    node.CreateInput("st", Sdf.ValueTypeNames.Float2).ConnectToSource(reader.ConnectableAPI(), "result")
    node.CreateOutput("rgb", Sdf.ValueTypeNames.Float3)
    return node


def make_material(stage, key, geom, material, rule):
    """A UsdPreviewSurface for one geom colour or one pictured surface."""
    path = f"/World/looks/{key}"
    out = UsdShade.Material.Define(stage, path)
    shader = UsdShade.Shader.Define(stage, f"{path}/surface")
    shader.CreateIdAttr("UsdPreviewSurface")
    floats = {"roughness": rule.get("roughness", 0.5), "metallic": rule.get("metallic", 0.0),
              "clearcoat": rule.get("clearcoat", 0.0), "clearcoatRoughness": rule.get("clearcoat_roughness", 0.1),
              "opacity": rule.get("opacity", geom["rgba"][3])}
    for name, value in floats.items():
        shader.CreateInput(name, Sdf.ValueTypeNames.Float).Set(float(value))
    if "specular_f0" in rule:
        f0 = rule["specular_f0"]
        shader.CreateInput("ior", Sdf.ValueTypeNames.Float).Set((1 + math.sqrt(f0)) / (1 - math.sqrt(f0)))
    diffuse, emissive = rule.get("diffuse", 1.0), rule.get("emissive", 0.0)
    colour_in = shader.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f)
    glow_in = shader.CreateInput("emissiveColor", Sdf.ValueTypeNames.Color3f)
    if material and "textures" in material:
        reader = UsdShade.Shader.Define(stage, f"{path}/st")
        reader.CreateIdAttr("UsdPrimvarReader_float2")
        reader.CreateInput("varname", Sdf.ValueTypeNames.Token).Set("st")
        reader.CreateOutput("result", Sdf.ValueTypeNames.Float2)
        picture = f"./{material['textures']['head_cam']}"
        tint = rule.get("tint", [1.0, 1.0, 1.0])
        for slot, name, scale in ((colour_in, "tex_diffuse", diffuse), (glow_in, "tex_emissive", emissive)):
            node = _texture(stage, path, name, picture, [scale * t for t in tint], reader)
            if "camera_scale" in rule:  # render.py rescales it for the camera it renders
                node.GetPrim().SetCustomDataByKey("camera_scale", rule["camera_scale"])
            slot.ConnectToSource(node.ConnectableAPI(), "rgb")
    else:
        linear = srgb_to_linear(rule.get("color", geom["rgba"][:3]))
        colour_in.Set(Gf.Vec3f(*[c * diffuse for c in linear]))
        glow_in.Set(Gf.Vec3f(*[c * emissive for c in linear]))
    out.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), "surface")
    return out


def _mesh(stage, path, verts, faces, normals=None, uvs=None):
    mesh = UsdGeom.Mesh.Define(stage, path)
    mesh.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(np.asarray(verts, np.float32)))
    mesh.CreateFaceVertexCountsAttr(Vt.IntArray([3] * len(faces)))
    mesh.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(np.asarray(faces, np.int32).ravel()))
    mesh.CreateSubdivisionSchemeAttr(UsdGeom.Tokens.none)
    mesh.CreateDoubleSidedAttr(True)
    if normals is not None:
        mesh.CreateNormalsAttr(Vt.Vec3fArray.FromNumpy(np.asarray(normals, np.float32)))
        mesh.SetNormalsInterpolation(UsdGeom.Tokens.faceVarying)
    if uvs is not None:
        st = UsdGeom.PrimvarsAPI(mesh).CreatePrimvar("st", Sdf.ValueTypeNames.TexCoord2fArray,
                                                     UsdGeom.Tokens.faceVarying)
        flipped = np.column_stack([uvs[:, 0], 1.0 - uvs[:, 1]]).astype(np.float32)  # MuJoCo counts v from the top
        st.Set(Vt.Vec2fArray.FromNumpy(flipped))
    return mesh


def make_shape(stage, path, geom, meshes, face_point=None):
    """The shape of one geom in its own frame (MuJoCo sizes are half extents, cylinders stand along z).

    `face_point` (in the geom's frame) turns a pictured mesh towards it."""
    kind, size = geom["type"], geom["size"]
    if kind == "mesh":
        part = lambda key: meshes.get(f"{geom['mesh']}/{key}")  # noqa: E731
        verts, faces, uvs = part("verts"), part("faces"), part("uvs")
        normals = part("normals") if uvs is not None else None  # pictured quads keep theirs
        if normals is None:
            normals = shapes.crease_normals(verts, faces, CREASE_DEG)
        if face_point is not None:
            order = shapes.inward_order(verts, faces, face_point)
            turned = lambda values: np.take_along_axis(values.reshape(len(faces), 3, -1), order[..., None], 1)  # noqa: E731
            faces = np.take_along_axis(faces, order, 1)
            sign = np.where(order[:, 1] == 2, -1.0, 1.0)[:, None, None]  # a turned face takes its normals with it
            normals = (turned(normals) * sign).reshape(-1, 3)
            uvs = None if uvs is None else turned(uvs).reshape(-1, 2)
        return _mesh(stage, path, verts, faces, normals, uvs)
    if kind == "cylinder":
        verts, faces = shapes.cylinder(size[0], size[1])
        return _mesh(stage, path, verts, faces, shapes.crease_normals(verts, faces, CREASE_DEG))
    if kind == "plane":
        x, y = size[0], size[1]
        return _mesh(stage, path, [[-x, -y, 0], [x, -y, 0], [x, y, 0], [-x, y, 0]], [[0, 1, 2], [0, 2, 3]])
    if kind == "box":
        shape = UsdGeom.Cube.Define(stage, path)
        shape.CreateSizeAttr(2.0)
        shape.CreateExtentAttr([(-1, -1, -1), (1, 1, 1)])
        UsdGeom.Xformable(shape).AddScaleOp().Set(Gf.Vec3f(*size))
        return shape
    if kind == "sphere":
        shape = UsdGeom.Sphere.Define(stage, path)
        shape.CreateRadiusAttr(size[0])
        return shape
    shape = UsdGeom.Capsule.Define(stage, path)
    shape.CreateRadiusAttr(size[0])
    shape.CreateHeightAttr(2 * size[1])
    shape.CreateAxisAttr(UsdGeom.Tokens.z)
    return shape


def in_frame(point, pose):
    """A world point in the frame of a pose (x, y, z, qw, qx, qy, qz)."""
    quat = Gf.Quatd(float(pose[3]), float(pose[4]), float(pose[5]), float(pose[6]))
    offset = Gf.Vec3d(*[float(p - q) for p, q in zip(point, pose[:3])])
    return list(Gf.Rotation(quat).GetInverse().TransformDir(offset))


def pose_ops(xform):
    """(translate, orient) ops of an Xform, in double precision."""
    return (xform.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble), xform.AddOrientOp(UsdGeom.XformOp.PrecisionDouble))


def set_pose(ops, pose):
    """pose: x, y, z, qw, qx, qy, qz."""
    ops[0].Set(Gf.Vec3d(float(pose[0]), float(pose[1]), float(pose[2])))
    ops[1].Set(Gf.Quatd(float(pose[3]), float(pose[4]), float(pose[5]), float(pose[6])))


def add_lights(stage, lights):
    dome = UsdLux.DomeLight.Define(stage, "/World/lights/dome")
    dome.CreateIntensityAttr(lights["dome"]["intensity"])
    dome.CreateColorAttr(Gf.Vec3f(*lights["dome"]["color"]))
    for lamp in lights["rects"]:  # a rect light shines along -z: straight down
        rect = UsdLux.RectLight.Define(stage, f"/World/lights/{lamp['name']}")
        rect.CreateWidthAttr(lamp["size"][0])
        rect.CreateHeightAttr(lamp["size"][1])
        rect.CreateIntensityAttr(lamp["intensity"])
        UsdGeom.Xformable(rect).AddTranslateOp().Set(Gf.Vec3d(*lamp["pos"]))


def build(bundle, looks):
    """Write BUNDLE/scene.usdc (poses of frame 0) and return its path."""
    bundle = Path(bundle)
    scene = json.loads((bundle / "scene.json").read_text())
    looks = lookfile.looks_for(looks, scene.get("scene_look", "photo"))
    with np.load(bundle / "meshes.npz") as z:
        meshes = {k: z[k] for k in z.files}
    with np.load(bundle / "frames.npz") as z:
        geom_pose, camera_pose = z["geom_pose"], z["camera_pose"]
    path = bundle / "scene.usdc"
    stage = Usd.Stage.CreateInMemory()
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    UsdGeom.SetStageMetersPerUnit(stage, 1.0)
    stage.SetDefaultPrim(UsdGeom.Xform.Define(stage, "/World").GetPrim())
    made = {}
    for column, geom in enumerate(scene["geoms"]):
        xform = UsdGeom.Xform.Define(stage, f"/World/geoms/g{geom['index']}")
        set_pose(pose_ops(xform), geom_pose[0, column])
        rule = rule_for(looks["materials"]["rules"], geom["material"], geom["name"])
        face = in_frame(looks["room_middle"], geom_pose[0, column]) if rule.get("light_passes") else None
        shape = make_shape(stage, f"/World/geoms/g{geom['index']}/shape", geom, meshes, face)
        key = material_key(geom, rule)
        if key not in made:
            made[key] = make_material(stage, key, geom, scene["materials"].get(geom["material"]), rule)
        UsdShade.MaterialBindingAPI.Apply(shape.GetPrim()).Bind(made[key])
        if rule.get("light_passes"):  # the pictured walls must not shut the ambient light out of the room
            UsdGeom.PrimvarsAPI(shape).CreatePrimvar("doNotCastShadows", Sdf.ValueTypeNames.Bool).Set(True)
    for name, camera in scene["cameras"].items():
        prim = UsdGeom.Camera.Define(stage, f"/World/cams/{name}")
        horizontal, vertical = apertures(camera["size"], camera["fovy_deg"])
        prim.CreateFocalLengthAttr(FOCAL_MM)
        prim.CreateHorizontalApertureAttr(horizontal)
        prim.CreateVerticalApertureAttr(vertical)
        prim.CreateClippingRangeAttr(Gf.Vec2f(0.01, 100.0))
        set_pose(pose_ops(prim), camera_pose[0, camera["column"]])  # MuJoCo and USD cameras look along -z, y up
    add_lights(stage, looks["lights"])
    stage.Export(str(path))
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("bundle")
    parser.add_argument("--looks", default=str(HERE / "looks.json"))
    args = parser.parse_args()
    path = build(args.bundle, json.loads(Path(args.looks).read_text()))
    print(f"wrote {path} ({path.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
