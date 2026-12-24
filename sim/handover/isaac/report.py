"""Isaac frames of one episode -> pictures and videos to judge them by.

  python sim/handover/isaac/report.py EPISODE BUNDLE --moments        print the frame numbers of the key moments
  python sim/handover/isaac/report.py EPISODE BUNDLE RENDER OUT [--real ep_0003] [--randomised]

OUT/compare.jpg   real | MuJoCo | Isaac at the key moments, three cameras (wrists turned upright)
OUT/overlay.jpg   Isaac with the robot outline of MuJoCo (green) and of Isaac (red); OUT/overlay.json: their IoU
OUT/<camera>.mp4  the Isaac frames as the robot's camera gives them; OUT/three_views.mp4: the three side by side
MuJoCo and Isaac frames go through the same ImagePipeline (exposure, blur, JPEG of the real cameras); --randomised adds
the episode's photometric, noise and blur values. Needs mujoco, opencv, imageio-ffmpeg (CPU render).
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from handover import gl  # noqa: E402
from handover.isaac import lookfile  # noqa: E402

LOOKS = Path(__file__).resolve().parent / "looks.json"  # its "exposure" replaces the bundle's gain for Isaac frames
CAMERAS = ("head_cam", "wrist_l_cam", "wrist_r_cam")
STREAM = {"head_cam": "head", "wrist_l_cam": "wrist_l", "wrist_r_cam": "wrist_r"}
CLOSED_RAD = 0.45  # a gripper joint over this is closing on something (as replay.py reads the demos)
# (label, column of the 16-value state, +1 closing / -1 opening, seconds after that event)
MOMENTS = (("start", None, 0, 1.0), ("left grasp", 7, 1, 1.0), ("hand-over", 15, 1, 0.8), ("drop", 15, -1, 0.3))
CELL_W, BAR = 448, 6


def moment_times(t, state):
    """{label: seconds} of the key moments, read from the gripper joints; a moment that never happens is left out."""
    out = {}
    for label, column, direction, after in MOMENTS:
        if column is None:
            out[label] = float(t[0] + after)
            continue
        edges = np.flatnonzero(np.diff((state[:, column] > CLOSED_RAD).astype(int)) == direction)
        if len(edges):
            out[label] = float(min(t[edges[0] + 1] + after, t[-1]))
    return out


def nearest(times, value):
    return int(np.argmin(np.abs(np.asarray(times) - value)))


def iou(a, b):
    """Intersection over union of two boolean masks; 1.0 when both are empty."""
    union = np.logical_or(a, b).sum()
    return float(np.logical_and(a, b).sum() / union) if union else 1.0


def upright(image, degrees):
    """The camera's picture turned `degrees` clockwise, the way it is read (the wrist cameras are mounted sideways)."""
    return np.rot90(image, -(degrees // 90) % 4).copy()


def episode_streams(episode):
    with np.load(Path(episode) / "streams.npz") as z:
        return z["t"], z["state"]


def real_episode(name):
    """(folder, t from 0, state, {stream: frame times}) of one real demo."""
    from handover.config import data_dir, load_config

    root = data_dir(load_config())
    if root is None:
        return None
    folder = root / name
    with np.load(folder / "streams.npz") as z:
        t0 = z["state_t"][0]
        return folder, z["state_t"] - t0, z["state"], {s: z[f"{s}_t"] - t0 for s in STREAM.values()}


def mujoco_frames(bundle, episode, frames, scene):
    """{(camera, frame): (BGR picture through the same pipeline, robot mask)} rendered by MuJoCo from the saved state."""
    import mujoco

    from handover.isaac import export
    from handover.realism import ImagePipeline
    from handover.world import use_camera_pictures, view_option

    meta, arrays, static = export.read_episode(episode)
    model, config, gains = export.episode_model(meta, static["randomisation"], bundle)
    replay = export.Replay(model, arrays)
    robot = [g["index"] for g in scene["geoms"] if g["robot"]]
    out = {}
    for camera in CAMERAS:
        width, height = scene["cameras"][camera]["size"]
        pipe = ImagePipeline(config["look"][camera], gains.get(camera), {}, camera, 0)
        with mujoco.Renderer(model, height=height, width=width) as renderer:
            gl.check(gl.renderer_name())
            for i in frames:
                data = replay(i)
                mujoco.mj_forward(model, data)
                use_camera_pictures(model, camera)
                renderer.update_scene(data, camera=camera, scene_option=view_option(camera))
                picture = pipe(renderer.render())[..., ::-1]
                renderer.enable_segmentation_rendering()
                seg = renderer.render()
                renderer.disable_segmentation_rendering()
                mask = np.isin(seg[..., 0], robot) & (seg[..., 1] == int(mujoco.mjtObj.mjOBJ_GEOM))
                out[camera, i] = picture, mask
    return out


def isaac_pipes(scene, randomised, looks=LOOKS):
    from handover.realism import ImagePipeline

    values = scene["randomisation"] if randomised else {}
    scene_looks = lookfile.load(looks, scene.get("scene_look", "photo"))
    exposure = {**(scene["exposure"] or {}), **scene_looks.get("exposure", {}).get("gain", {})}
    return {c: ImagePipeline(scene["look"][c], exposure.get(c), values, c, scene["seed"]) for c in CAMERAS}


def read_frame(render, camera, i, pipe):
    """One Isaac frame as the recorded stream would hold it (BGR)."""
    import cv2

    image = cv2.imread(str(Path(render) / camera / f"{i:06d}.jpg"))
    return None if image is None else pipe(image[..., ::-1])[..., ::-1]


def cell(image, title, width=CELL_W, height=None):
    """The picture fitted into a width x height cell with its title."""
    import cv2

    height = height or image.shape[0] * width // image.shape[1]
    scale = min(width / image.shape[1], height / image.shape[0])
    small = cv2.resize(image, (int(image.shape[1] * scale), int(image.shape[0] * scale)), interpolation=cv2.INTER_AREA)
    out = np.zeros((height, width, 3), np.uint8)
    top, left = (height - small.shape[0]) // 2, (width - small.shape[1]) // 2
    out[top:top + small.shape[0], left:left + small.shape[1]] = small
    for colour, thick in (((0, 0, 0), 4), ((0, 255, 255), 1)):
        cv2.putText(out, title, (6, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.55, colour, thick, cv2.LINE_AA)
    return out


def grid(rows):
    """Stack rows of equally sized cells with white bars."""
    bar = lambda h, w: np.full((h, w, 3), 255, np.uint8)  # noqa: E731
    lines = [np.hstack([np.hstack([c, bar(c.shape[0], BAR)]) for c in row]) for row in rows]
    return np.vstack([np.vstack([line, bar(BAR, line.shape[1])]) for line in lines])


def pictures(args, scene):
    import cv2

    t, state = episode_streams(args.episode)
    moments = moment_times(t, state)
    frames = {label: nearest(t, at) for label, at in moments.items()}
    mujoco_side = mujoco_frames(args.bundle, args.episode, sorted(set(frames.values())), scene)
    real = real_episode(args.real)
    real_moments = moment_times(real[1], real[2]) if real else {}
    pipes = isaac_pipes(scene, False)
    compare_rows, overlay_rows, scores = [], [], {}
    for camera in CAMERAS:
        turn = scene["cameras"][camera]["rotate_to_upright_deg"]
        height = CELL_W * 376 // 672 if turn == 0 else CELL_W  # a wrist stands upright: a square cell
        room = " room" if scene.get("scene_look") == "room" else ""
        sim_names = (f"MuJoCo{room}", f"Isaac{room}")
        rows = {name: [] for name in ("real", *sim_names)}
        overlay = []
        for label, i in frames.items():
            title = f"{STREAM[camera]} {label}"
            picture, mask = mujoco_side[camera, i]
            isaac = read_frame(args.render, camera, i, pipes[camera])
            if isaac is None:
                raise SystemExit(f"no Isaac frame {i} of {camera} under {args.render}")
            shown = np.zeros_like(picture)
            if real and label in real_moments:
                index = nearest(real[3][STREAM[camera]], real_moments[label])
                shown = cv2.imread(str(real[0] / STREAM[camera] / f"{index:06d}.jpg"))
            for name, image in zip(rows, (shown, picture, isaac)):
                rows[name].append(cell(upright(image, turn), f"{name} {title}", CELL_W, height))
            drawn = isaac.copy()
            found = cv2.imread(str(Path(args.render) / "masks" / f"{camera}_{i:06d}.png"), cv2.IMREAD_GRAYSCALE)
            for robot, colour in ((found > 127 if found is not None else None, (0, 0, 255)), (mask, (0, 255, 0))):
                if robot is not None:
                    contours, _ = cv2.findContours(robot.astype(np.uint8), cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
                    cv2.drawContours(drawn, contours, -1, colour, 1)
            score = iou(found > 127, mask) if found is not None else None
            scores[title] = None if score is None else round(score, 4)
            text = f"{title} IoU {score:.3f}" if score is not None else title
            overlay.append(cell(upright(drawn, turn), text, CELL_W, height))
        compare_rows += list(rows.values())
        overlay_rows.append(overlay)
    out = Path(args.out)
    quality = [cv2.IMWRITE_JPEG_QUALITY, 90]
    cv2.imwrite(str(out / "compare.jpg"), grid(compare_rows), quality)
    cv2.imwrite(str(out / "overlay.jpg"), grid(overlay_rows), quality)
    summary = {"frames": frames, "sim_seconds": moments, "real_episode": args.real if real else None,
               "real_seconds": real_moments, "robot_mask_iou": scores}
    (out / "overlay.json").write_text(json.dumps(summary, indent=1))
    return summary


def videos(args, scene):
    """The per-camera videos and the three-view video of the frames Isaac rendered."""
    from handover.record import VideoWriter

    found = sorted(int(p.stem) for p in (Path(args.render) / "head_cam").glob("*.jpg"))
    out, pipes = Path(args.out), isaac_pipes(scene, args.randomised)
    writers = {c: VideoWriter(out / f"{STREAM[c]}.mp4", tuple(scene["cameras"][c]["size"]), scene["fps"], crf=18)
               for c in CAMERAS}
    wrist_w = 214  # a wrist picture turned upright, at the head's height (even for the codec)
    three = VideoWriter(out / "three_views.mp4", (672 + 2 * wrist_w, 376), scene["fps"], crf=20)
    for i in found:
        row = []
        for camera in CAMERAS:
            image = read_frame(args.render, camera, i, pipes[camera])
            writers[camera].add(image[..., ::-1])
            turned = upright(image, scene["cameras"][camera]["rotate_to_upright_deg"])
            row.append(cell(turned, STREAM[camera], 672 if camera == "head_cam" else wrist_w, 376))
        three.add(np.hstack(row)[..., ::-1])
    for writer in [*writers.values(), three]:
        writer.close()
    return len(found)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("episode")
    parser.add_argument("bundle")
    parser.add_argument("render", nargs="?")
    parser.add_argument("out", nargs="?")
    parser.add_argument("--moments", action="store_true", help="only print the key frame numbers, comma separated")
    parser.add_argument("--real", default="ep_0003", help="real demo shown beside (its own times of the same moments)")
    parser.add_argument("--randomised", action="store_true", help="videos with the episode's image randomisation")
    args = parser.parse_args()
    t, state = episode_streams(args.episode)
    if args.moments:
        print(",".join(str(nearest(t, at)) for at in moment_times(t, state).values()))
        return
    if not args.render or not args.out:
        parser.error("RENDER and OUT are needed")
    gl.setup(False)
    Path(args.out).mkdir(parents=True, exist_ok=True)
    scene = json.loads((Path(args.bundle) / "scene.json").read_text())
    print(json.dumps(pictures(args, scene)))
    print(f"videos: {videos(args, scene)} frames in {args.out}")


if __name__ == "__main__":
    main()
