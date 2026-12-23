"""Real frames beside sim renders at the same recorded joint state, three cameras, a few instants of one demo.

  python sim/handover/compare.py [--episode ep_0001] [--times 0 10 19] [--out sim/out/handover/real_vs_sim.jpg]

Each row: real | sim | half-and-half overlay (where edges double, the camera or the model is off).
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from handover import gl  # noqa: E402

CAMERA_OF = {"head": "head_cam", "wrist_l": "wrist_l_cam", "wrist_r": "wrist_r_cam"}
CELL_H = 376
# gripper close-ups of ep_0001 at the configured camera sizes: (label, camera, t, crop x, y, w, h)
CLOSEUPS = [("open", "wrist_l", 12.0, 0, 0, 240, 240), ("open", "wrist_r", 14.5, 0, 0, 240, 240),
            ("open", "head", 14.5, 210, 170, 170, 170), ("closed", "wrist_l", 16.0, 0, 0, 240, 240),
            ("closed", "wrist_r", 23.6, 0, 0, 240, 240), ("closed", "head", 23.6, 20, 80, 190, 190)]


def closeups(cameras, model, data, demo, config, gains, box, table_z, out):
    """Real | sim crops round the grippers, open and closed, in all three cameras."""
    import cv2
    import numpy as np

    from handover import replay
    from handover.realism import ImagePipeline

    cells = []
    for label, cam, t, x, y, w, h in CLOSEUPS:
        replay.pose_scene(model, data, demo, t, config, box, table_z)
        name = CAMERA_OF[cam]
        pipe = ImagePipeline(config["look"][name], (gains or {}).get(name), {}, name, 0)
        pair = []
        for title, image in (("real", cv2.imread(str(demo.frame_path(cam, t)))),
                             ("sim", cv2.cvtColor(pipe(cameras.render(data, name)), cv2.COLOR_RGB2BGR))):
            crop = cv2.resize(image[y:y + h, x:x + w], (480, 480), interpolation=cv2.INTER_CUBIC)
            cv2.putText(crop, f"{title} {cam} {label} t={t:g}s", (8, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
            pair.append(crop)
        cells.append(cv2.copyMakeBorder(np.hstack(pair), 0, 8, 0, 8, cv2.BORDER_CONSTANT, value=(255, 255, 255)))
    cv2.imwrite(str(out), np.vstack([np.hstack(cells[:3]), np.hstack(cells[3:])]))
    print(out)


def compare(episode_name, times, out, gpu=False, close_up=False):
    gl.setup(gpu)
    import cv2
    import mujoco
    import numpy as np

    from handover import replay, textures
    from handover.config import OUT_DIR, data_dir, load_config
    from handover.realism import ImagePipeline
    from handover.record import Cameras
    from handover.world import build_model

    config = load_config()
    root = data_dir(config)
    if root is None:
        raise SystemExit("the real demos are not on this machine (config data.dir / HANDOVER_REAL_DATA)")
    found, gains = textures.build(config)
    demo = replay.Demo(root / episode_name)
    table_z = config["table"]["height_m"]
    box = config["box"]["calibration_poses"].get(episode_name, config["box"]["nominal_pose"])
    model = build_model(config, config["task"]["bottle_positions"][0], box, found)
    data = mujoco.MjData(model)
    cameras = Cameras(model, config)
    if close_up:
        closeups(cameras, model, data, demo, config, gains, box, table_z,
                 Path(out) if out else OUT_DIR / "gripper_closeup.jpg")
        cameras.close()
        return
    rows = []
    for t in times:
        replay.pose_scene(model, data, demo, t, config, box, table_z)
        row = []
        for cam, name in CAMERA_OF.items():
            real = cv2.imread(str(demo.frame_path(cam, t)))
            pipe = ImagePipeline(config["look"][name], (gains or {}).get(name), {}, name, 0)
            sim = cv2.cvtColor(pipe(cameras.render(data, name)), cv2.COLOR_RGB2BGR)
            blend = cv2.addWeighted(real, 0.5, sim, 0.5, 0)
            cells = []
            for label, image in (("real", real), ("sim", sim), ("overlay", blend)):
                image = cv2.resize(image, (image.shape[1] * CELL_H // image.shape[0], CELL_H))
                cv2.putText(image, f"{label} {cam} t={t:g}s", (8, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
                cells.append(image)
            row.append(np.vstack(cells))
        rows.append(np.hstack(row))
    cameras.close()
    out = Path(out) if out else OUT_DIR / "real_vs_sim.jpg"
    out.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out), np.vstack([np.vstack([r, np.full((8, r.shape[1], 3), 255, np.uint8)]) for r in rows]))
    print(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--episode", default="ep_0001")
    parser.add_argument("--times", type=float, nargs="+", default=[0.0, 14.5, 19.0])
    parser.add_argument("--out")
    parser.add_argument("--gpu", action="store_true", help="render on the GPU (default: CPU)")
    parser.add_argument("--closeup", action="store_true", help="gripper close-ups instead: open and closed, three cameras")
    args = parser.parse_args()
    compare(args.episode, args.times, args.out, args.gpu, args.closeup)


if __name__ == "__main__":
    main()
