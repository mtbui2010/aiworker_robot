"""Run handover episodes and report the success rate judged from the sim state.

  python sim/handover/run.py --seed 3 --save                     one episode, joints and videos in sim/out/handover/
  python sim/handover/run.py --bottle 0.6 0.3 --save             one episode with a given bottle position
  python sim/handover/run.py --episodes 50 --jobs 8              success rate over random scenes (physics only)
  python sim/handover/run.py --episodes 5 --save --randomize all

Needs a Python with mujoco, numpy, opencv and imageio-ffmpeg; renders on the CPU only.
"""
import argparse
import json
import sys
import time
from multiprocessing import get_context
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from handover import gl  # noqa: E402


def one(job):
    """One episode in this process; job = dict(seed, bottle, fixed_box, randomize, gpu, folder or None)."""
    if job["folder"]:
        gl.setup(job["gpu"])
    from handover import realism, sampling
    from handover.config import load_config
    from handover.episode import Episode

    base = load_config()
    seed = job["seed"]
    today = sampling.day(base, seed, job.get("day"))  # the recording day this episode copies (the room look has two)
    xy, box = sampling.scene(today, seed)
    xy = job["bottle"] or xy
    if job.get("places"):  # bottle places of a region (outside.py) instead of the demos' ones
        region = json.loads(Path(job["places"]).read_text())
        xy = sampling.from_cells(region["cells"], region["cell_m"], seed)
    if job["fixed_box"]:
        box = base["box"]["nominal_pose"]
    switches = realism.parse(job["randomize"])
    values = realism.draw(today, switches, seed)
    config = realism.scene_config(today, values)
    textures, gains, folder = {}, None, job["folder"] and Path(job["folder"])
    if folder:
        from handover import textures as pictures
        textures, gains = pictures.build(base)  # pictures are cut with the calibrated (not the jittered) cameras
        textures = realism.table_pictures(textures, values, folder / "pictures")
    episode = Episode(config, xy, box, textures, shift=values.get("distractors"), tune=realism.tune_lights(values))
    recorder = None
    if folder:
        from handover.realism import ROBOT_CAMERAS
        from handover.record import STREAMS, Recorder, save
        cameras = tuple(STREAMS) if job["overview"] else ROBOT_CAMERAS
        recorder = Recorder(folder, episode, config, gains, values, seed, cameras)
    started = time.time()
    verdict = episode.run(on_sample=recorder)
    result = {"seed": seed, "bottle_xy": episode.bottle_xy, "box_pose": episode.box_pose, "success": verdict["success"],
              "reason": verdict["reason"], "sim_s": round(episode.t, 2), "wall_s": round(time.time() - started, 1)}
    if recorder:
        recorder.close()
        for extra in (folder / "pictures").glob("*.png"):
            extra.unlink()
        day = {"day": config["day"]} if "day" in config else {}
        save(folder, episode, verdict, seed=seed, randomize=sorted(switches), textures=bool(textures), **day)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seed", type=int, default=0, help="first seed (scene = seed)")
    parser.add_argument("--episodes", type=int, default=1)
    parser.add_argument("--jobs", type=int, default=1, help="parallel processes")
    parser.add_argument("--bottle", type=float, nargs=2, metavar=("X", "Y"), help="bottle position instead of a random one")
    parser.add_argument("--fixed-box", action="store_true", help="box at the nominal pose instead of a random one")
    parser.add_argument("--day", help="only this recording day of the look (config days), e.g. 2026-12-23")
    parser.add_argument("--places", help="JSON of bottle cells (outside.py): each episode's bottle stands inside one of them")
    parser.add_argument("--randomize", default="", help="'all' or a comma list of switches (realism.py)")
    parser.add_argument("--save", action="store_true", help="joints at 15 Hz and camera videos of every episode")
    parser.add_argument("--out", help="output folder (default sim/out/handover/episodes)")
    parser.add_argument("--gpu", action="store_true", help="render on the GPU (default: CPU, gl.py); about 0.3 GB per job")
    parser.add_argument("--no-overview", action="store_true", help="only the three robot cameras (a training set)")
    args = parser.parse_args()
    from handover.config import OUT_DIR
    out = Path(args.out) if args.out else OUT_DIR / "episodes"
    jobs = [{"seed": seed, "bottle": args.bottle, "fixed_box": args.fixed_box, "randomize": args.randomize, "gpu": args.gpu,
             "overview": not args.no_overview, "places": args.places, "day": args.day,
             "folder": str(out / f"ep_{seed:04d}") if args.save else None}
            for seed in range(args.seed, args.seed + args.episodes)]
    if args.save:  # the pictures are built once, not by every worker at the same time
        gl.setup(args.gpu)
        from handover import textures
        from handover.config import load_config
        found, _ = textures.build(load_config())
        print(f"surface pictures from the real frames: {len(found)}" if found else "no real data: plain colours")
    if args.jobs > 1:
        with get_context("spawn").Pool(args.jobs) as pool:
            results = pool.map(one, jobs)
    else:
        results = [one(job) for job in jobs]
    for r in results:
        print(f"seed {r['seed']:4d} bottle {r['bottle_xy']} box {r['box_pose']} "
              f"{'success' if r['success'] else 'FAIL: ' + r['reason']} ({r['sim_s']} s sim, {r['wall_s']} s wall)")
    done = sum(r["success"] for r in results)
    print(f"success {done}/{len(results)}")
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps({"randomize": args.randomize, "results": results}, indent=1))


if __name__ == "__main__":
    main()
