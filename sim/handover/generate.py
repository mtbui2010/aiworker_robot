"""Unattended: record room-look episodes until N succeeded, then export exactly N of them and check the format.

  <sim python> sim/handover/generate.py --out DIR --name NAME --count 800 --seed 30000 [--places places.json]
      --lerobot <lerobot python> --teleop ROBOT_TELEOP --manifest MANIFEST.json --real REAL_DATASET [--parts 4]

DIR gets episodes/, lerobot/NAME, status.txt (one line per step) and DONE when all of it worked. Each chunk renders on
the GPU while there is room and no training run (--beside-training: room is enough); a chunk whose GPU fills up is
stopped and redone on the CPU.
"""
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHUNK = 100
BUSY_MIB = 12000  # others holding more than this leave no safe room: a training guard stops near 23 GB in total
GPU_JOBS, CPU_JOBS = 10, 16  # CPU: not all 24 cores, a training run feeds its GPU from them


def computing(listing, mine):
    """[(pid, MiB)] of the compute programs not in `mine`, from nvidia-smi "pid, used_memory" lines."""
    out = []
    for line in listing.strip().splitlines():
        pid, used = [part.strip() for part in line.split(",")[:2]]
        if int(pid) not in mine and used.isdigit():
            out.append((int(pid), int(used)))
    return out


def busy(programs, command_of, beside_training=False):
    """True when the others hold too much of the GPU, or (unless `beside_training`) a training run computes on it."""
    training = not beside_training and any("train" in command_of(pid) for pid, _ in programs)
    return training or sum(used for _, used in programs) > BUSY_MIB


def command_line(pid):
    try:
        return Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace")
    except OSError:
        return ""


def family(root):
    """The pids of a process and all it started."""
    children = {}
    for stat in Path("/proc").glob("[0-9]*/stat"):
        try:
            text = stat.read_text()
        except OSError:
            continue
        children.setdefault(int(text.rsplit(")", 1)[1].split()[1]), []).append(int(stat.parent.name))
    out, todo = set(), [root]
    while todo:
        pid = todo.pop()
        out.add(pid)
        todo += children.get(pid, [])
    return out


def gpu_busy(mine=frozenset(), beside_training=False):
    listing = subprocess.run(["nvidia-smi", "--query-compute-apps=pid,used_memory", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, check=False).stdout
    return busy(computing(listing, mine), command_line, beside_training)


def successes(episodes):
    """Episode folders that finished with a successful verdict, in name order."""
    out = []
    for folder in sorted(episodes.glob("ep_*")):
        meta = folder / "meta.json"
        if meta.is_file() and json.loads(meta.read_text())["verdict"]["success"]:
            out.append(folder)
    return out


def split(items, parts):
    """`items` in `parts` runs of nearly the same length, order kept."""
    size, extra = divmod(len(items), parts)
    out, start = [], 0
    for k in range(parts):
        end = start + size + (k < extra)
        out.append(items[start:end])
        start = end
    return out


def status(out, line):
    stamp = time.strftime("%H:%M:%S")
    with (out / "status.txt").open("a") as handle:
        handle.write(f"{stamp} {line}\n")
    print(stamp, line, flush=True)


def chunk(out, seed, count, args, gpu):
    """Record `count` episodes from `seed`; False when the GPU was taken mid-way and the chunk was stopped."""
    command = [sys.executable, str(HERE / "run.py"), "--seed", str(seed), "--episodes", str(count), "--save", "--no-overview",
               "--randomize", "all", "--jobs", str(args.gpu_jobs if gpu else CPU_JOBS), "--out", str(out / "episodes")]
    command += (["--gpu"] if gpu else []) + (["--places", args.places] if args.places else [])
    command += ["--day", args.day] if args.day else []
    env = {**os.environ, "HANDOVER_SCENE": "room", "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "LP_NUM_THREADS": "1"}
    with (out / "generate.log").open("a") as log:
        process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT, env=env, start_new_session=True)
        while process.poll() is None:
            time.sleep(10)
            if gpu and gpu_busy(family(process.pid), args.beside_training):
                os.killpg(process.pid, 15)  # our own session only
                process.wait()
                return False
    if process.returncode:
        raise SystemExit(f"run.py failed with {process.returncode}; see {out / 'generate.log'}")
    return True


def record(out, args):
    attempts, next_seed, target = 0, args.seed, args.count
    while len(successes(out / "episodes")) < target:
        missing = target - len(successes(out / "episodes"))
        count = min(CHUNK, max(int(missing * 1.06) + 2, 12))
        gpu = not gpu_busy(beside_training=args.beside_training)
        status(out, f"chunk seed {next_seed} n {count} on {'GPU' if gpu else 'CPU'}; {target - missing}/{target} done")
        if not chunk(out, next_seed, count, args, gpu):
            status(out, "the GPU got another user: chunk stopped, redone on the CPU")
            continue
        attempts += count
        next_seed += count
    status(out, f"recorded: {len(successes(out / 'episodes'))} successful of {attempts} attempts")
    return attempts


def export(out, name, count, args):
    """`count` successful episodes, exported in parts side by side and joined into one dataset."""
    groups = split(successes(out / "episodes")[:count], args.parts)
    processes, roots = [], []
    for k, group in enumerate(groups):
        links = out / "parts" / f"links_{k}"
        links.mkdir(parents=True, exist_ok=True)
        for folder in group:
            if not (links / folder.name).exists():
                (links / folder.name).symlink_to(folder.resolve())
        root = out / "parts" / f"{name}_{k}"
        roots.append(root)
        command = [args.lerobot, str(HERE / "export_lerobot.py"), "--episodes", str(links), "--teleop", args.teleop,
                   "--manifest", args.manifest, "--out", str(root), "--name", name]
        log = (out / f"export_{k}.log").open("w")
        processes.append(subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT))
    if any(p.wait() for p in processes):
        raise SystemExit(f"an export failed; see {out}/export_*.log")
    status(out, f"exported {len(groups)} parts; joining")
    target = out / "lerobot" / name
    subprocess.run([args.lerobot, str(HERE / "join_parts.py"), str(target), *map(str, roots)], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("--out", "--name", "--lerobot", "--teleop", "--manifest", "--real"):
        parser.add_argument(name, required=True)
    parser.add_argument("--count", type=int, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--places")
    parser.add_argument("--day", help="only this recording day of the look")
    parser.add_argument("--beside-training", action="store_true", help="use the GPU next to a training run if it has room")
    parser.add_argument("--gpu-jobs", type=int, default=GPU_JOBS, help="render workers on the GPU (about 0.4 GB each)")
    parser.add_argument("--parts", type=int, default=4)
    args = parser.parse_args()
    out = Path(args.out)
    (out / "episodes").mkdir(parents=True, exist_ok=True)
    started = time.time()
    record(out, args)
    export(out, args.name, args.count, args)
    check = subprocess.run([args.lerobot, str(HERE / "check_dataset.py"), str(out / "lerobot" / args.name), args.real,
                            str(out / "dataset_frames.jpg")], capture_output=True, text=True, check=False)
    (out / "check.log").write_text(check.stdout + check.stderr)
    status(out, f"format check exit {check.returncode}; {round((time.time() - started) / 60)} min in all")
    if check.returncode == 0:
        (out / "DONE").write_text("")


if __name__ == "__main__":
    main()
