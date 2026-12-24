"""Render a bundle's frames in Isaac Sim, kinematically: poses are written per frame, no physics runs.

  python sim/handover/isaac/guard.py ... -- /venv/issac_venv/bin/python sim/handover/isaac/render.py BUNDLE OUT
      [--frames 0,90,200 | --stride 1] [--cameras head_cam] [--masks 0,90] [--looks looks.json]

One camera at a time (each has its own surface pictures and sees or does not see the head). Writes OUT/<camera>/
<frame>.png (raw orientation, as the real camera), OUT/masks/<camera>_<frame>.png (robot pixels) and OUT/stats.json.
Always run it under guard.py.
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))  # run as a script inside Isaac: its neighbours are plain modules
import lookfile  # noqa: E402


def frame_list(spec, stride, total):
    """The frames asked for: a comma list, else every `stride`-th of the episode."""
    if spec:
        return [i for i in (int(v) for v in spec.split(",")) if 0 <= i < total]
    return list(range(0, total, max(1, stride)))


def moving(geom_pose, tolerance=1e-6):
    """Columns of geom_pose (T, G, 7) that change during the episode."""
    return np.flatnonzero(np.abs(geom_pose - geom_pose[:1]).max(axis=(0, 2)) > tolerance)


def robot_mask(ids, labels, robot_indices):
    """Pixels whose prim path belongs to a robot geom."""
    wanted = [int(k) for k, path in labels.items()
              if "/World/geoms/g" in str(path) and int(str(path).split("/World/geoms/g")[1].split("/")[0]) in robot_indices]
    return np.isin(ids, wanted)


class Stage:
    """The opened USD stage: moves geoms and cameras, swaps the pictures of a camera."""

    def __init__(self, stage, scene, bundle, frames_data):
        import usdscene
        from pxr import Sdf, UsdGeom

        self.stage, self.scene, self.bundle, self.Sdf = stage, scene, bundle, Sdf
        self.geom_pose, self.camera_pose = frames_data["geom_pose"], frames_data["camera_pose"]
        self.usdscene, self.UsdGeom = usdscene, UsdGeom
        ops = lambda path: tuple(UsdGeom.Xformable(stage.GetPrimAtPath(path)).GetOrderedXformOps()[:2])  # noqa: E731
        self.moving = [(c, ops(f"/World/geoms/g{scene['geoms'][c]['index']}")) for c in moving(self.geom_pose)]
        self.cameras = {name: ops(f"/World/cams/{name}") for name in scene["cameras"]}
        # what follows a camera's exposure, with the value it was built with
        self.scaled, self.lights = [], []
        for prim in stage.Traverse():
            path = str(prim.GetPath())
            kind = prim.GetCustomDataByKey("camera_scale")
            if kind:
                attr = prim.GetAttribute("inputs:scale")
                self.scaled.append((attr, tuple(attr.Get()), kind))
            elif path.startswith("/World/lights/"):
                attr = prim.GetAttribute("inputs:intensity")
                self.lights.append((attr, attr.Get()))

    def pose(self, frame, camera):
        with self.Sdf.ChangeBlock():
            for column, ops in self.moving:
                self.usdscene.set_pose(ops, self.geom_pose[frame, column])
            self.usdscene.set_pose(self.cameras[camera], self.camera_pose[frame, self.scene["cameras"][camera]["column"]])

    def dress(self, camera):
        """The pictures, the visible geoms and the exposure of one camera."""
        from pxr import Gf

        for attr, base, kind in self.scaled:
            factor = lookfile.camera_factor(self.scene, kind, camera)
            attr.Set(Gf.Vec4f(*[v * factor for v in base[:3]], 1.0))
        for attr, base in self.lights:
            attr.Set(base * lookfile.camera_factor(self.scene, "exposure", camera))
        for name, material in self.scene["materials"].items():
            if "textures" not in material:
                continue
            for slot in ("tex_diffuse", "tex_emissive"):
                attr = self.stage.GetAttributeAtPath(f"/World/looks/{self.usdscene.prim_name(name)}/{slot}.inputs:file")
                if attr:
                    attr.Set(self.Sdf.AssetPath(str((self.bundle / material["textures"][camera]).resolve())))
        for geom in self.scene["geoms"]:
            if any(geom["hidden_from"]):
                image = self.UsdGeom.Imageable(self.stage.GetPrimAtPath(f"/World/geoms/g{geom['index']}"))
                image.MakeInvisible() if camera in geom["hidden_from"] else image.MakeVisible()


def render(args, app, looks):
    import carb
    import cv2
    import omni.replicator.core as rep
    import omni.usd

    bundle, out = Path(args.bundle).resolve(), Path(args.out).resolve()
    scene = json.loads((bundle / "scene.json").read_text())
    looks = lookfile.looks_for(looks, scene.get("scene_look", "photo"))
    with np.load(bundle / "frames.npz") as z:
        data = {k: z[k] for k in z.files}
    frames = frame_list(args.frames, args.stride, len(data["t"]))
    masks = set(frame_list(args.masks, 1, len(data["t"]))) if args.masks else set()
    robot = {g["index"] for g in scene["geoms"] if g["robot"]}
    started = time.time()
    context = omni.usd.get_context()
    context.open_stage(str(bundle / "scene.usdc"))
    for _ in range(10):
        app.update()
    settings = carb.settings.get_settings()
    for key, value in looks["render"]["settings"].items():
        settings.set(key, value)
    rep.orchestrator.set_capture_on_play(False)
    stage = Stage(context.get_stage(), scene, bundle, data)
    subframes = args.subframes or looks["render"]["subframes"]
    stats = {"open_stage_s": None, "renderer": looks["render"]["renderer"], "subframes": subframes, "cameras": {},
             "frames": len(frames), "moving_geoms": len(stage.moving)}
    stats["open_stage_s"] = round(time.time() - started, 2)
    for camera in args.cameras.split(",") if args.cameras else list(scene["cameras"]):
        folder = out / camera
        folder.mkdir(parents=True, exist_ok=True)
        warm = time.time()
        stage.dress(camera)
        stage.pose(frames[0], camera)
        width, height = scene["cameras"][camera]["size"]
        fine = looks["render"].get("supersample", 1)  # render larger, then average down: finer detail in the pictures
        product = rep.create.render_product(f"/World/cams/{camera}", (width * fine, height * fine))
        rgb = rep.AnnotatorRegistry.get_annotator("rgb")
        rgb.attach([product])
        ids = None
        if masks:
            ids = rep.AnnotatorRegistry.get_annotator("instance_id_segmentation_fast", init_params={"colorize": False})
            ids.attach([product])
        for _ in range(looks["render"]["warmup_frames"]):
            rep.orchestrator.step(rt_subframes=subframes, delta_time=0.0, pause_timeline=True)
        warm = time.time() - warm
        seconds = []
        for i in frames:
            tick = time.time()
            stage.pose(i, camera)
            rep.orchestrator.step(rt_subframes=subframes, delta_time=0.0, pause_timeline=True)
            image = np.asarray(rgb.get_data())
            if fine > 1:
                image = cv2.resize(image, (width, height), interpolation=cv2.INTER_AREA)
            cv2.imwrite(str(folder / f"{i:06d}.jpg"), image[..., 2::-1], [cv2.IMWRITE_JPEG_QUALITY, 97])
            seconds.append(time.time() - tick)
            if i in masks:
                found = ids.get_data()
                mask = robot_mask(np.asarray(found["data"]), found["info"]["idToLabels"], robot)[::fine, ::fine]
                (out / "masks").mkdir(exist_ok=True)
                cv2.imwrite(str(out / "masks" / f"{camera}_{i:06d}.png"), mask.astype(np.uint8) * 255)
        rgb.detach()
        if ids:
            ids.detach()
        product.destroy()
        stats["cameras"][camera] = {"warmup_s": round(warm, 2), "s_per_frame": round(float(np.mean(seconds)), 4),
                                    "s_per_frame_median": round(float(np.median(seconds)), 4),
                                    "s_total": round(float(np.sum(seconds)), 2)}
        print(f"render: {camera} {len(frames)} frames, {np.mean(seconds):.3f} s/frame", flush=True)
    stats["render_total_s"] = round(time.time() - started, 2)
    (out / "stats.json").write_text(json.dumps(stats, indent=1))
    print(f"render: FINISHED {json.dumps(stats)}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("bundle")
    parser.add_argument("out")
    parser.add_argument("--frames", default="", help="comma list of frame numbers (default: by --stride)")
    parser.add_argument("--stride", type=int, default=1)
    parser.add_argument("--cameras", default="", help="comma list (default: all three)")
    parser.add_argument("--masks", default="", help="frames to also write the robot mask of")
    parser.add_argument("--subframes", type=int, default=0, help="render samples per frame (default: looks.json)")
    parser.add_argument("--looks", default=str(HERE / "looks.json"))
    args = parser.parse_args()
    looks = json.loads(Path(args.looks).read_text())
    booted = time.time()
    from isaacsim import SimulationApp  # must come before any other Isaac or pxr import

    app = SimulationApp({"headless": True, "renderer": looks["render"]["renderer"], "width": 672, "height": 376,
                         "multi_gpu": False})
    print(f"render: app up after {time.time() - booted:.1f} s", flush=True)
    try:
        render(args, app, looks)
    finally:
        app.close()


if __name__ == "__main__":
    main()
