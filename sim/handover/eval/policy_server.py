"""One policy behind stdin/stdout, run by the LeRobot Python. It sees only what a request carries.

  <lerobot python> sim/handover/eval/policy_server.py --checkpoint PRETRAINED_DIR
  <lerobot python> sim/handover/eval/policy_server.py --replay        answers with recorded actions (proof of the loop)

Requests (protocol.py): {"op": "reset", "seed"} then {"op": "chunk", "task"} with the arrays head, wrist_l, wrist_r
(H x W x 3 uint8 RGB, as in the training set) and state (16 joint values). The answer holds "actions" (H x 16, rad).
Only the replay also gets "actions" at reset and "step" (actions executed at the observation) with each request.
"""
import argparse
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402
import protocol  # noqa: E402

CAMERAS = ("head", "wrist_l", "wrist_r")


class Replay:
    """The recorded actions from the step of the observation on; the last one is held."""

    n_action_steps = 50

    def reset(self, seed, arrays):
        self.actions = arrays["actions"].astype(np.float32)

    def chunk(self, header, arrays):
        index = np.minimum(np.arange(header["step"], header["step"] + self.n_action_steps), len(self.actions) - 1)
        return self.actions[index]


class Checkpoint:
    """A trained LeRobot policy with its own pre and post processors, loaded on the GPU."""

    def __init__(self, path):
        import torch
        from lerobot.configs.policies import PreTrainedConfig
        from lerobot.policies.factory import get_policy_class, make_pre_post_processors

        self.torch = torch
        config = PreTrainedConfig.from_pretrained(path)
        self.policy = get_policy_class(config.type).from_pretrained(path).to("cuda").eval()
        self.pre, self.post = make_pre_post_processors(self.policy.config, pretrained_path=path)
        self.n_action_steps = self.policy.config.n_action_steps

    def reset(self, seed, arrays):
        self.seed, self.requests = seed, 0
        self.policy.reset()

    def chunk(self, header, arrays):
        torch = self.torch
        batch = {"observation.state": torch.from_numpy(arrays["state"].astype(np.float32)), "task": header["task"]}
        for camera in CAMERAS:
            image = torch.from_numpy(arrays[camera]).permute(2, 0, 1).float() / 255.0
            batch[f"observation.images.{camera}"] = image
        torch.manual_seed(self.seed * 1000 + self.requests)  # the same scene gives the same sampling noise again
        self.requests += 1
        with torch.no_grad():
            actions = self.post(self.policy.predict_action_chunk(self.pre(batch)))
        return actions[0].float().cpu().numpy()


def serve(policy, read, write):
    while True:
        header, arrays = protocol.receive(read)
        if header is None or header["op"] == "close":
            return
        if header["op"] == "reset":
            policy.reset(header["seed"], arrays)
            protocol.send(write, {"n_action_steps": policy.n_action_steps})
        else:
            started = time.perf_counter()
            actions = policy.chunk(header, arrays)
            protocol.send(write, {"ms": 1000 * (time.perf_counter() - started)}, {"actions": actions})


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    what = parser.add_mutually_exclusive_group(required=True)
    what.add_argument("--checkpoint", help="pretrained_model folder of a LeRobot checkpoint (read only)")
    what.add_argument("--replay", action="store_true")
    args = parser.parse_args()
    read, write = sys.stdin.buffer, os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)  # whatever a library prints goes to stderr: stdout carries the messages only
    serve(Replay() if args.replay else Checkpoint(args.checkpoint), read, write)


if __name__ == "__main__":
    main()
