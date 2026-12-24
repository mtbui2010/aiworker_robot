"""Evaluate one policy (or the replay of recorded actions, or the scripted expert) over fixed scenes.

  python sim/handover/eval/run.py --checkpoint PRETRAINED --name smolvla_real --condition code_default \\
      --policy-python LEROBOT_PYTHON --out DIR
  python sim/handover/eval/run.py --replay EPISODES_DIR --limit 10 --condition recorded --policy-python ... --out DIR
  python sim/handover/eval/run.py --expert --out DIR                the scripted expert on the same scenes (physics)

Run it with a Python that has mujoco; renders on the CPU (as the training data was). One JSON and one npz (joint
positions per 15 Hz tick, for videos) per episode in DIR/<name>/<condition>/; episodes already there are skipped.
--jobs N splits the scenes over N processes, each with its own policy process.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from handover import gl  # noqa: E402

POLICY_ENV = {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "TOKENIZERS_PARALLELISM": "false",
              "PYTHONDONTWRITEBYTECODE": "1", "OMP_NUM_THREADS": "2", "MKL_NUM_THREADS": "2"}
# several processes each taking every core slow one another down
PART_ENV = {"LP_NUM_THREADS": "2", "OMP_NUM_THREADS": "2"}


def load_settings(path=HERE / "eval.json"):
    data = json.loads(Path(path).read_text())
    flat = {k: data[k]["value"] for k in ("task", "fps", "time_limit_s", "settle_after_s", "latency_ticks")}
    return {**flat, "seeds": data["seeds"], "conditions": data["conditions"]}


class PolicyProcess:
    """The policy in its own Python; it gets the images, the joints and the task, nothing more."""

    def __init__(self, python, checkpoint, task, log):
        from handover.eval import protocol
        self.protocol, self.task, self.replay = protocol, task, checkpoint is None
        what = ["--replay"] if self.replay else ["--checkpoint", str(checkpoint)]
        self.log = open(log, "ab")
        # the environment as it was before gl.setup hid the GPU from this process
        self.process = subprocess.Popen([python, str(HERE / "policy_server.py"), *what], env={**ORIGINAL_ENV, **POLICY_ENV},
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.log)
        self.ms = []

    def _ask(self, header, arrays=None):
        self.protocol.send(self.process.stdin, header, arrays)
        answer, out = self.protocol.receive(self.process.stdout)
        if answer is None:
            raise RuntimeError(f"the policy process ended: see {self.log.name}")
        return answer, out

    def reset(self, seed, actions=None):
        answer, _ = self._ask({"op": "reset", "seed": seed}, {"actions": actions} if self.replay else None)
        self.n_action_steps = answer["n_action_steps"]

    def __call__(self, images, state, step):
        header = {"op": "chunk", "task": self.task, **({"step": step} if self.replay else {})}
        answer, out = self._ask(header, {**images, "state": state})
        self.ms.append(answer["ms"])
        return out["actions"], self.n_action_steps

    def close(self):
        self.protocol.send(self.process.stdin, {"op": "close"})
        self.process.wait(timeout=60)
        self.log.close()


def scenes_of(args, settings):
    """[(scene, recorded actions or None, folder name)] of this run."""
    from handover.eval import scenes
    if args.replay:
        import numpy as np
        out = []
        for episode in sorted(Path(args.replay).glob("ep_*"))[:args.limit]:
            meta = json.loads((episode / "meta.json").read_text())
            actions = np.load(episode / "streams.npz")["action"].astype("float32")
            out.append((scenes.recorded_scene(meta), actions, episode.name))
        return out
    first = settings["seeds"]["first"]
    count = args.limit or settings["seeds"]["count"]
    return [(scenes.eval_scene(seed), None, f"ep_{seed}") for seed in range(first, first + count)]


def expert(episode):
    from handover.eval.stages import StageTracker
    tracker, observer = StageTracker(), episode.observer

    def watch(t):
        seen = observer(t)
        tracker.update(seen)
        return seen

    episode.observer = watch
    verdict = episode.run()
    return {**tracker.result(verdict), "reason": verdict["reason"], "ended": "script", "stopped_s": round(episode.t, 2),
            "events": verdict["events"]}


def run_part(args, settings, folder):
    """The episodes of this process (every --parts-th of the list)."""
    import numpy as np

    from handover.eval import executor, scenes
    from handover.eval.loop import Observation, rollout

    condition = settings["conditions"][args.condition]
    todo = []
    for i, (scene, actions, name) in enumerate(scenes_of(args, settings)):
        done = folder / f"{name}.json"
        if done.exists() and json.loads(done.read_text()).get("scene_look", "photo") != scene["scene_look"]:
            raise SystemExit(f"{done} is from another scene look: use another --out")
        if i % args.parts == args.part and not done.exists():
            todo.append((scene, actions, name))
    if not todo:
        return
    policy = None
    if not args.expert:
        policy = PolicyProcess(args.policy_python, args.checkpoint, settings["task"], folder / f"policy_{args.part}.log")
        io = executor.real()[2]
    for scene, actions, name in todo:
        started = time.time()
        episode, config, values, gains = scenes.build(scene, folder / "pictures" / name)
        if args.expert:
            result, log = expert(episode), None
        else:
            policy.reset(scene["seed"], actions)
            policy.ms = []
            observation = Observation(episode, config, values, gains, scene["seed"], (io.prepare_head, io.prepare_wrist))
            result, log = rollout(episode, observation, policy, condition, settings)
            observation.close()
            np.savez_compressed(folder / f"{name}.npz", **log)
            result["inference_ms_median"] = round(float(np.median(policy.ms)), 1)
        shutil.rmtree(folder / "pictures" / name, ignore_errors=True)  # recoloured tables of a randomised replay
        result = {**scene, "name": name, **result, "wall_s": round(time.time() - started, 1)}
        (folder / f"{name}.json").write_text(json.dumps(result, indent=1))
        print(f"{args.name}/{args.condition} {name}: " + " ".join(k for k in ("reach", "grasp", "lift", "handover",
              "success") if result[k]) + f" | {result['ended']} at {result['stopped_s']} s ({result['wall_s']} s wall)",
              flush=True)
    if policy:
        policy.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--checkpoint", help="pretrained_model folder (read only)")
    parser.add_argument("--replay", help="folder of saved sim episodes (ep_*/) whose actions are replayed")
    parser.add_argument("--expert", action="store_true")
    parser.add_argument("--name", help="name of the model in the results")
    parser.add_argument("--condition", default="code_default", help="a condition of eval.json")
    parser.add_argument("--policy-python", help="the Python with lerobot and torch")
    parser.add_argument("--out", required=True)
    parser.add_argument("--limit", type=int, help="only the first N scenes")
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--parts", type=int, default=1, help=argparse.SUPPRESS)
    parser.add_argument("--part", type=int, default=0, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not (args.checkpoint or args.replay or args.expert):
        parser.error("one of --checkpoint, --replay, --expert")
    args.name = args.name or ("replay" if args.replay else "expert" if args.expert else None)
    if not args.name:
        parser.error("--name is needed with --checkpoint")
    gl.setup()  # CPU rendering, like the training data
    settings = load_settings()
    folder = Path(args.out).resolve() / args.name / args.condition
    folder.mkdir(parents=True, exist_ok=True)
    if args.jobs > 1:
        from handover import textures
        from handover.config import load_config
        textures.build(load_config())  # once, not by every process at the same time
        command = [sys.executable, str(Path(__file__).resolve()), *sys.argv[1:], "--jobs", "1", "--parts", str(args.jobs)]
        env = {**PART_ENV, **ORIGINAL_ENV}
        parts = [subprocess.Popen([*command, "--part", str(i)], env=env) for i in range(args.jobs)]
        raise SystemExit(max(p.wait() for p in parts))
    run_part(args, settings, folder)


ORIGINAL_ENV = dict(os.environ)

if __name__ == "__main__":
    main()
