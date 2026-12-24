"""Episode folder -> render bundle: what another renderer needs to redraw it, computed by MuJoCo (no physics, no GPU).

The model is rebuilt from config.json, the values the episode drew (scene_state.npz) and its meta.json; every saved frame
is replayed with forward kinematics and checked against the recorded body and camera poses.

  [HANDOVER_SCENE=room] python sim/handover/isaac/export.py EPISODE_DIR BUNDLE_DIR     (the look it was saved in)

Bundle: scene.json (geoms, materials, cameras), meshes.npz, frames.npz (geom and camera poses per frame), textures/.
Needs mujoco and opencv; the real demo frames for the surface pictures (plain colours without them).
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

import numpy as np

SIM_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SIM_DIR))
from handover import gl  # noqa: E402

if __name__ == "__main__":
    gl.setup(False)  # the surface pictures are cut with a CPU render, before mujoco is imported

import mujoco  # noqa: E402

from handover import realism, room  # noqa: E402
from handover.config import load_config  # noqa: E402
from handover.world import BOTTLE, BOX, HEAD_GROUP, ROBOT_CAMERAS, build_model  # noqa: E402

VISIBLE_GROUPS = (0, 1, 2, HEAD_GROUP)  # group 3 holds the collision shapes
DEFAULT_RGBA = (0.5, 0.5, 0.5, 1.0)     # MuJoCo's "no colour given": the material's colour applies
TOLERANCE_M = 1e-3                      # replayed bodies and cameras against the recorded ones
PRIMITIVES = {int(getattr(mujoco.mjtGeom, f"mjGEOM_{kind.upper()}")): kind  # plain ints: the model's arrays hold those
              for kind in ("plane", "sphere", "capsule", "cylinder", "box", "mesh")}


def read_episode(folder):
    """(meta, arrays, static values) of one saved episode."""
    folder = Path(folder)
    meta = json.loads((folder / "meta.json").read_text())
    with np.load(folder / "scene_state.npz") as z:
        arrays = {k: z[k] for k in z.files}
    return meta, arrays, json.loads(str(arrays["static_json"]))


def episode_model(meta, values, work, textured=True):
    """(model, config, exposure gain per camera) exactly as the episode was built."""
    base = load_config()
    config = realism.scene_config(base, values)
    pictures, gains = {}, None
    if textured and meta.get("textures"):
        from handover import textures
        pictures, gains = textures.build(base)  # cut with the calibrated cameras, as at record time
        pictures = realism.table_pictures(pictures, values, Path(work) / "pictures")
    model = build_model(config, meta["bottle_xy"], meta["box_pose"], pictures, meta["table_height_m"],
                        values.get("distractors"))
    return model, config, gains or {}


class Replay:
    """Puts a model into the recorded state of one frame."""

    def __init__(self, model, arrays):
        self.model, self.data, self.arrays = model, mujoco.MjData(model), arrays
        self.joints = [model.joint(str(n)).qposadr[0] for n in arrays["joint_names"]]
        self.bodies = [model.body(str(n)).id for n in arrays["body_names"]]
        self.cameras = [model.camera(str(n)).id for n in arrays["camera_names"]]
        self.free = {name: model.joint(model.body(name).jntadr[0]).qposadr[0] for name in (BOTTLE, BOX)}
        self.order = [str(n) for n in arrays["body_names"]]

    def __call__(self, i):
        data = self.data
        data.qpos[self.joints] = self.arrays["joint_pos"][i]
        for name, adr in self.free.items():
            data.qpos[adr:adr + 7] = self.arrays["body_pose"][i, self.order.index(name)]
        mujoco.mj_kinematics(self.model, data)
        mujoco.mj_camlight(self.model, data)
        return data

    def error_m(self, i):
        """Largest distance between the replayed and the recorded body and camera positions of frame i."""
        bodies = self.data.xpos[self.bodies] - self.arrays["body_pose"][i, :, :3]
        cameras = self.data.cam_xpos[self.cameras] - self.arrays["camera_pose"][i, :, :3]
        return float(max(np.linalg.norm(bodies, axis=1).max(), np.linalg.norm(cameras, axis=1).max()))


def quats(matrices):
    """(N, 9) rotation matrices -> (N, 4) quaternions (w, x, y, z)."""
    out = np.zeros((len(matrices), 4))
    for quat, matrix in zip(out, matrices):
        mujoco.mju_mat2Quat(quat, matrix)
    return out


def visible(model, geom):
    """Whether any robot camera can see this geom at all."""
    matid = model.geom_matid[geom]
    alpha = model.geom_rgba[geom, 3] if matid < 0 else model.mat_rgba[matid, 3]
    return int(model.geom_group[geom]) in VISIBLE_GROUPS and alpha > 0


def geom_rgba(model, geom):
    """The colour MuJoCo draws: the geom's own, else its material's."""
    matid = model.geom_matid[geom]
    if matid < 0 or not np.allclose(model.geom_rgba[geom], DEFAULT_RGBA):
        return [float(v) for v in model.geom_rgba[geom]]
    return [float(v) for v in model.mat_rgba[matid]]


def mesh_arrays(model, mesh):
    """Vertices, triangles, and per-corner normals and texture coordinates of a compiled mesh."""
    va, vn = model.mesh_vertadr[mesh], model.mesh_vertnum[mesh]
    fa, fn = model.mesh_faceadr[mesh], model.mesh_facenum[mesh]
    na = model.mesh_normaladr[mesh]
    out = {"verts": model.mesh_vert[va:va + vn].astype(np.float32), "faces": model.mesh_face[fa:fa + fn].copy(),
           "normals": model.mesh_normal[na + model.mesh_facenormal[fa:fa + fn]].reshape(-1, 3).astype(np.float32)}
    ta = model.mesh_texcoordadr[mesh]
    if ta >= 0:
        out["uvs"] = model.mesh_texcoord[ta + model.mesh_facetexcoord[fa:fa + fn]].reshape(-1, 2).astype(np.float32)
    return out


def texture_image(model, texid):
    """RGB pixels of a loaded 2D texture, top row first."""
    height, width = model.tex_height[texid], model.tex_width[texid]
    channels, adr = model.tex_nchannel[texid], model.tex_adr[texid]
    pixels = model.tex_data[adr:adr + height * width * channels].reshape(height, width, channels)
    return pixels[..., :3]


def material_entry(model, matid, cameras, folder):
    """One material of the bundle; a pictured surface gets one PNG per camera."""
    import cv2

    name = model.material(matid).name or f"mat_{matid}"
    entry = {"name": name, "emission": float(model.mat_emission[matid]), "specular": float(model.mat_specular[matid]),
             "shininess": float(model.mat_shininess[matid])}
    if name.startswith("tex_"):
        entry["textures"] = {}
        for camera in cameras:
            texid = model.texture(f"{name}__{camera}").id
            path = Path(folder) / "textures" / f"{name}__{camera}.png"
            path.parent.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(path), texture_image(model, texid)[..., ::-1])
            entry["textures"][camera] = f"textures/{path.name}"
    return entry


def scene_tables(model, folder):
    """(geom entries, material entries, mesh arrays) of everything a robot camera can see."""
    geoms, materials, meshes = [], {}, {}
    for g in range(model.ngeom):
        if not visible(model, g):
            continue
        body = model.body(model.geom_bodyid[g])
        kind, matid = PRIMITIVES[int(model.geom_type[g])], int(model.geom_matid[g])
        entry = {"index": g, "name": model.geom(g).name, "body": body.name, "type": kind,
                 "size": [float(v) for v in model.geom_size[g]], "rgba": geom_rgba(model, g), "material": None,
                 "hidden_from": ["head_cam"] if model.geom_group[g] == HEAD_GROUP else []}
        if matid >= 0:
            if matid not in materials:
                materials[matid] = material_entry(model, matid, ROBOT_CAMERAS, folder)
            entry["material"] = materials[matid]["name"]
        if kind == "mesh":
            mesh = int(model.geom_dataid[g])
            entry["mesh"] = model.mesh(mesh).name or f"mesh_{mesh}"
            for key, value in mesh_arrays(model, mesh).items():
                meshes[f"{entry['mesh']}/{key}"] = value
        geoms.append(entry)
    return geoms, {m["name"]: m for m in materials.values()}, meshes


def is_robot(model, geom):
    """Whether the geom belongs to the robot (its root body hangs under the welded base)."""
    body = model.geom_bodyid[geom]
    return body > 0 and model.body(model.body_rootid[body]).name == "base_link"


def camera_factor(model, config):
    """What a renderer must scale per camera in the room look (its pictures hold true colours; room.expose does the same).

    Call on a freshly built model. Empty for the photo look, which dims the whole frame instead."""
    if config.get("scene_look") != "room":
        return {}
    exposure = {c: config["room"]["exposure"][c] for c in ROBOT_CAMERAS}
    return {"exposure": exposure, "table_light": {c: room.table_light(model, gain) for c, gain in exposure.items()}}


def bundle_scene(model, config, gains, folder):
    """(scene.json fields that do not change over the episode, mesh arrays) of one model."""
    geoms, materials, meshes = scene_tables(model, folder)
    for geom in geoms:
        geom["robot"] = bool(is_robot(model, geom["index"]))
    cameras = {name: {"column": i, "size": list(config["cameras"][name]["size"]),
                      "fovy_deg": float(model.cam_fovy[model.camera(name).id]),
                      "rotate_to_upright_deg": config["cameras"][name].get("rotate_to_upright_deg", 0)}
               for i, name in enumerate(ROBOT_CAMERAS)}
    scene = {"cameras": cameras, "geoms": geoms, "materials": materials, "exposure": gains, "look": config["look"],
             "scene_look": config.get("scene_look", "photo"), "camera_factor": camera_factor(model, config)}
    return scene, meshes


def write_bundle(folder, scene, meshes, t, geom_pose, camera_pose):
    """camera_pose: (T, 3, 7) in the order of ROBOT_CAMERAS."""
    (folder / "scene.json").write_text(json.dumps(scene, indent=1))
    np.savez_compressed(folder / "meshes.npz", **meshes)
    np.savez_compressed(folder / "frames.npz", t=t, geom_pose=np.array(geom_pose, np.float32),
                        camera_pose=np.array(camera_pose, np.float32))
    shutil.rmtree(folder / "pictures", ignore_errors=True)


def export(episode, folder):
    """Write the bundle of one episode; returns its summary."""
    episode, folder = Path(episode), Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    meta, arrays, static = read_episode(episode)
    values = static["randomisation"]
    model, config, gains = episode_model(meta, values, folder)
    scene, meshes = bundle_scene(model, config, gains, folder)
    indices = [g["index"] for g in scene["geoms"]]
    replay = Replay(model, arrays)
    poses, worst = [], 0.0
    for i in range(len(arrays["t"])):
        data = replay(i)
        poses.append(np.c_[data.geom_xpos[indices], quats(data.geom_xmat[indices])])
        worst = max(worst, replay.error_m(i))
    if worst > TOLERANCE_M:
        raise RuntimeError(f"replay differs from the recording by {worst * 1000:.1f} mm: not the model of this episode "
                           "(was it saved in the other scene look? HANDOVER_SCENE)")
    names = [str(n) for n in arrays["camera_names"]]
    scene.update(episode=episode.name, fps=meta["fps"], seed=meta["seed"], stages=meta["stages"], randomisation=values,
                 replay_error_mm=round(worst * 1000, 4))
    write_bundle(folder, scene, meshes, arrays["t"], poses, arrays["camera_pose"][:, [names.index(c) for c in ROBOT_CAMERAS]])
    return {"frames": len(arrays["t"]), "geoms": len(scene["geoms"]), "materials": len(scene["materials"]),
            "scene_look": scene["scene_look"], "replay_error_mm": worst * 1000}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("episode", help="saved episode folder (meta.json, scene_state.npz)")
    parser.add_argument("bundle", help="output folder")
    args = parser.parse_args()
    print(json.dumps(export(args.episode, args.bundle)))


if __name__ == "__main__":
    main()
