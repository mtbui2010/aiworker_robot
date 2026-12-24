"""How close the sim backgrounds come to real pictures: MuJoCo and Isaac posed at the joints of real demos.

  HANDOVER_SCENE=room python sim/handover/isaac/aligned.py bundle BUNDLE --episodes ep_0028 ep_0031 ep_0033
  (usdscene.py, then render.py BUNDLE RENDER under guard.py)
  HANDOVER_SCENE=room python sim/handover/isaac/aligned.py score BUNDLE RENDER OUT [--shown ep_0028]

Same joints, so the pictures line up pixel for pixel: the measures of room_compare.py (similarity, colour, edges, matches)
over background pixels only, the same pixels hidden for both renderers. Instants: start, grasp, hand-over, drop.
Writes OUT/aligned.json and OUT/aligned.jpg (real / MuJoCo / Isaac of one demo). Needs mujoco and opencv (CPU render).
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from handover import gl  # noqa: E402

if __name__ == "__main__":
    gl.setup(False)  # before mujoco is imported

from handover.isaac import report  # noqa: E402

MEASURES = ("similarity", "colour", "edges", "matches")


def summarise(rows):
    """{camera or "all": {renderer: {measure: mean}}} of per-picture rows."""
    out = {}
    for camera in [*report.STREAM.values(), "all"]:
        for renderer in ("mujoco", "isaac"):
            chosen = [r for r in rows if r["renderer"] == renderer and camera in (r["camera"], "all")]
            if chosen:
                out.setdefault(camera, {})[renderer] = {k: round(sum(r[k] for r in chosen) / len(chosen), 3) for k in MEASURES}
    return out


def bundle(folder, episodes):
    """A render bundle whose frames are the moments of real demos, with MuJoCo's pictures, masks and the real frames."""
    import cv2
    import mujoco

    from handover import replay, room_compare, textures
    from handover.config import data_dir, load_config
    from handover.isaac import export
    from handover.realism import ImagePipeline
    from handover.world import BOTTLE, ROBOT_CAMERAS, build_model, quat_of, use_camera_pictures, view_option

    folder.mkdir(parents=True, exist_ok=True)
    config = load_config()
    root = data_dir(config)
    pictures, gains = textures.build(config)
    table_z = config["table"]["height_m"]
    model = build_model(config, config["task"]["bottle_positions"][0], config["box"]["nominal_pose"], pictures)
    scene, meshes = export.bundle_scene(model, config, gains or {}, folder)
    indices = [g["index"] for g in scene["geoms"]]
    data = mujoco.MjData(model)
    grasp = np.array(config["task"]["grasp_point_link7"])
    renderers = {c: mujoco.Renderer(model, height=config["cameras"][c]["size"][1], width=config["cameras"][c]["size"][0])
                 for c in ROBOT_CAMERAS}
    gl.check(gl.renderer_name())
    for name in ("mujoco", "real", "mask"):
        (folder / name).mkdir(exist_ok=True)
    geom_pose, camera_pose, frames = [], [], []
    for episode in episodes:
        demo = replay.Demo(root / episode)
        times = room_compare.moments(demo)
        box = config["box"]["calibration_poses"].get(episode, config["box"]["nominal_pose"])
        for moment, t in times.items():
            position, rotation = room_compare.bottle_at(replay, model, data, demo, t, grasp, table_z, times)
            replay.pose_scene(model, data, demo, min(t, demo.t_left_grasp), config, box, table_z)
            replay.set_robot(model, data, *demo.at(t))
            adr = model.joint(model.body(BOTTLE).jntadr[0]).qposadr[0]
            data.qpos[adr:adr + 3], data.qpos[adr + 3:adr + 7] = position, quat_of(rotation)
            mujoco.mj_forward(model, data)
            i = len(frames)
            frames.append({"episode": episode, "moment": moment, "t": round(float(t), 2)})
            geom_pose.append(np.c_[data.geom_xpos[indices], export.quats(data.geom_xmat[indices])])
            ids = [model.camera(c).id for c in ROBOT_CAMERAS]
            camera_pose.append(np.c_[data.cam_xpos[ids], export.quats(data.cam_xmat[ids])])
            for camera in ROBOT_CAMERAS:
                stream, renderer = report.STREAM[camera], renderers[camera]
                use_camera_pictures(model, camera)
                renderer.update_scene(data, camera=camera, scene_option=view_option(camera))
                pipe = ImagePipeline(config["look"][camera], (gains or {}).get(camera), {}, camera, 0)
                cv2.imwrite(str(folder / "mujoco" / f"{stream}_{i}.png"), pipe(renderer.render())[..., ::-1])
                hidden = room_compare.foreground(renderer, model, data, camera, view_option)
                cv2.imwrite(str(folder / "mask" / f"{stream}_{i}.png"), hidden.astype(np.uint8) * 255)
                cv2.imwrite(str(folder / "real" / f"{stream}_{i}.png"), cv2.imread(str(demo.frame_path(stream, t))))
    for renderer in renderers.values():
        renderer.close()
    scene.update(episode="real demos", fps=15, seed=0, stages=[], randomisation={}, frames=frames)
    export.write_bundle(folder, scene, meshes, np.arange(len(frames), dtype=float), geom_pose, camera_pose)
    return {"frames": len(frames), "scene_look": scene["scene_look"]}


def score(folder, render, out, shown):
    """The four measures of MuJoCo and Isaac against the real frames, and the sheet of one demo."""
    import cv2

    from handover import room_compare

    scene = json.loads((folder / "scene.json").read_text())
    pipes = report.isaac_pipes(scene, False)
    out.mkdir(parents=True, exist_ok=True)
    rows, columns = [], {camera: {"real": [], "MuJoCo room": [], "Isaac room": []} for camera in report.CAMERAS}
    for i, frame in enumerate(scene["frames"]):
        for camera in report.CAMERAS:
            stream = report.STREAM[camera]
            read = lambda kind: cv2.imread(str(folder / kind / f"{stream}_{i}.png"))  # noqa: E731, B023
            real, mujoco_picture = read("real"), read("mujoco")
            hidden = read("mask")[..., 0] > 127
            isaac = report.read_frame(render, camera, i, pipes[camera])
            for renderer, picture in (("mujoco", mujoco_picture), ("isaac", isaac)):
                rows.append({"renderer": renderer, "camera": stream, "episode": frame["episode"], "moment": frame["moment"],
                             **room_compare.numbers(cv2, np, real, picture, hidden)})
            if frame["episode"] == shown:
                turn = scene["cameras"][camera]["rotate_to_upright_deg"]
                for name, picture in zip(columns[camera], (real, mujoco_picture, isaac)):
                    height = report.CELL_W * 376 // 672 if turn == 0 else report.CELL_W
                    title = f"{name} {stream} {frame['moment']}"
                    columns[camera][name].append(report.cell(report.upright(picture, turn), title, report.CELL_W, height))
    if columns["head_cam"]["real"]:
        sheet = report.grid([cells for per_camera in columns.values() for cells in per_camera.values()])
        cv2.imwrite(str(out / "aligned.jpg"), sheet, [cv2.IMWRITE_JPEG_QUALITY, 90])
    summary = summarise(rows)
    (out / "aligned.json").write_text(json.dumps({"summary": summary, "pairs": rows}, indent=1))
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=("bundle", "score"))
    parser.add_argument("bundle", type=Path)
    parser.add_argument("render", type=Path, nargs="?")
    parser.add_argument("out", type=Path, nargs="?")
    parser.add_argument("--episodes", nargs="+", default=["ep_0028", "ep_0031", "ep_0033"])
    parser.add_argument("--shown", default="ep_0028", help="the demo of aligned.jpg")
    args = parser.parse_args()
    if args.step == "bundle":
        print(json.dumps(bundle(args.bundle, args.episodes)))
        return
    if not args.render or not args.out:
        parser.error("score needs RENDER and OUT")
    for camera, per_renderer in score(args.bundle, args.render, args.out, args.shown).items():
        for renderer, values in per_renderer.items():
            print(camera, renderer, " ".join(f"{k} {v}" for k, v in values.items()))


if __name__ == "__main__":
    main()
