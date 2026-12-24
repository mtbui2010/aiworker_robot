"""Plain camera videos of saved runs, redrawn from their joint positions (no physics, so exactly the judged run).

  python sim/handover/eval/videos.py DIR --name MODEL --condition C [--successes 2 --failures 2] [--jobs 4]

One folder per episode in DIR/videos/<model>_<condition>_<episode>_<ok|fail>/ with head.mp4, wrist_l.mp4, wrist_r.mp4
(as the camera sees it, 15 Hz) and overview.mp4. Successes: the first by seed; failures: the first of the stage where
this model failed most.
"""
import argparse
import json
import sys
from collections import Counter
from multiprocessing import get_context
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from handover import gl  # noqa: E402
from handover.eval.report import furthest  # noqa: E402


def pick(results, successes, failures):
    """The episodes to show: the first successes, then failures of the most common failure stage (others fill up)."""
    good = [r for r in results if r["success"]][:successes]
    bad = [r for r in results if not r["success"]]
    common = Counter(furthest(r) for r in bad)
    bad.sort(key=lambda r: (-common[furthest(r)], r["name"]))
    return good + bad[:failures]


def draw(job):
    gl.setup()
    import mujoco
    import numpy as np

    from handover.eval import scenes
    from handover.record import STREAMS, Cameras, VideoWriter
    from handover.realism import ROBOT_CAMERAS, ImagePipeline

    source, target, result = Path(job["source"]), Path(job["target"]), job["result"]
    target.mkdir(parents=True, exist_ok=True)
    episode, config, values, gains = scenes.build(result, target / "pictures")
    cameras = Cameras(episode.model, config)
    pipes = {c: ImagePipeline(config["look"][c], (gains or {}).get(c), values, c, result["seed"]) for c in ROBOT_CAMERAS}
    writers = {c: VideoWriter(target / f"{STREAMS[c]}.mp4", cameras.sizes[c], crf=28) for c in STREAMS}
    for qpos in np.load(source / f"{result['name']}.npz")["qpos"]:
        episode.data.qpos[:] = qpos
        mujoco.mj_forward(episode.model, episode.data)
        for camera, writer in writers.items():
            frame = cameras.render(episode.data, camera)
            writer.add(pipes[camera](frame) if camera in pipes else frame)
    for writer in writers.values():
        writer.close()
    cameras.close()
    for picture in (target / "pictures").glob("*.png"):
        picture.unlink()
    if (target / "pictures").is_dir():
        (target / "pictures").rmdir()
    print(target, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder")
    parser.add_argument("--name", required=True)
    parser.add_argument("--condition", required=True)
    parser.add_argument("--successes", type=int, default=2)
    parser.add_argument("--failures", type=int, default=2)
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    root = Path(args.folder).resolve()
    source = root / args.name / args.condition
    results = [json.loads(p.read_text()) for p in sorted(source.glob("ep_*.json"))]
    jobs = [{"source": str(source), "result": r,
             "target": str(root / "videos" / f"{args.name}_{args.condition}_{r['name']}_{'ok' if r['success'] else 'fail'}")}
            for r in pick(results, args.successes, args.failures)]
    with get_context("spawn").Pool(args.jobs) as pool:
        pool.map(draw, jobs)


if __name__ == "__main__":
    main()
