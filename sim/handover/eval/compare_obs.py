"""Is what the policy is fed the same as what it was trained on? First frames: training sets against the eval loop.

  <lerobot python> compare_obs.py frames --dataset DIR --episode 0 --out FILE.npz       first frame, state, names
  <mujoco python>  compare_obs.py sheet --sim-frames F.npz --sim-episode DIR --real-frames F.npz --seed 90000 --out DIR

`sheet` renders the loop's observation of the same sim episode (its randomisation included) and of an evaluation seed,
prints the pixel and state differences and writes obs_vs_training.jpg (rows: real training frame, sim training frame,
loop on that sim episode, loop on the evaluation seed; columns: head, wrist_l, wrist_r).
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
CAMERAS = ("head", "wrist_l", "wrist_r")


def frames(args):
    from lerobot.datasets.lerobot_dataset import LeRobotDataset

    data = LeRobotDataset("local/x", root=args.dataset, episodes=[args.episode], video_backend="pyav")
    item = data[0]
    out = {c: (item[f"observation.images.{c}"].permute(1, 2, 0).numpy() * 255).round().astype(np.uint8) for c in CAMERAS}
    names = data.meta.features["observation.state"]["names"]
    np.savez_compressed(args.out, state=item["observation.state"].numpy(), names=np.array(names),
                        task=np.array(item["task"]), **out)


def observe(scene, scratch):
    import mujoco

    from handover.episode import CONTROL_HZ, SUBSTEPS
    from handover.eval import executor, scenes
    from handover.eval.loop import Observation

    episode, config, values, gains = scenes.build(scene, scratch)
    io = executor.real()[2]
    observation = Observation(episode, config, values, gains, scene["seed"], (io.prepare_head, io.prepare_wrist))
    mujoco.mj_step(episode.model, episode.data, nstep=CONTROL_HZ * SUBSTEPS // 3)
    out = {**observation.images(), "state": observation.state()}
    observation.close()
    return out


def sheet(args):
    from handover import gl
    gl.setup()
    import cv2

    from handover.eval import scenes
    from handover.world import STATE_NAMES

    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    sim, real = dict(np.load(args.sim_frames)), dict(np.load(args.real_frames))
    meta = json.loads((Path(args.sim_episode) / "meta.json").read_text())
    loop = observe(scenes.recorded_scene(meta), out / "pictures")
    new = observe(scenes.eval_scene(args.seed), out / "pictures")
    print("state names match the training set:", list(sim["names"]) == STATE_NAMES == list(real["names"]))
    print("task of the training sets:", sim["task"], "|", real["task"])
    print("state, loop - sim training frame, max abs rad:", float(np.abs(loop["state"] - sim["state"]).max().round(4)))
    print("state, eval start - real training frame, max abs rad:", float(np.abs(new["state"] - real["state"]).max().round(3)))
    rows = []
    for label, source in (("real train", real), ("sim train", sim), ("loop same ep", loop), (f"loop seed {args.seed}", new)):
        tiles = []
        for camera in CAMERAS:
            image = source[camera]
            assert image.shape == sim[camera].shape == real[camera].shape, (camera, image.shape, sim[camera].shape)
            height = 320
            tile = cv2.resize(image, (round(image.shape[1] * height / image.shape[0]), height))
            tile = np.ascontiguousarray(tile[..., ::-1])
            cv2.putText(tile, f"{label} {camera}", (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
            tiles.append(tile)
        rows.append(np.hstack(tiles))
    for camera in CAMERAS:
        diff = lambda a, b: float(np.abs(a[camera].astype(float) - b[camera].astype(float)).mean())  # noqa: E731
        print(f"{camera} {sim[camera].shape}: mean abs pixel difference (0..255) loop vs sim training frame "
              f"{diff(loop, sim):.1f}; loop(eval seed) vs real training frame {diff(new, real):.1f}; "
              f"sim training vs real training {diff(sim, real):.1f}")
    cv2.imwrite(str(out / "obs_vs_training.jpg"), np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 85])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    a = sub.add_parser("frames")
    a.add_argument("--dataset", required=True)
    a.add_argument("--episode", type=int, default=0)
    a.add_argument("--out", required=True)
    b = sub.add_parser("sheet")
    for name in ("--sim-frames", "--sim-episode", "--real-frames", "--out"):
        b.add_argument(name, required=True)
    b.add_argument("--seed", type=int, default=90000)
    args = parser.parse_args()
    (frames if args.command == "frames" else sheet)(args)


if __name__ == "__main__":
    main()
