"""One closed-loop run: sim state -> the policy's observation -> action chunks -> vla_bin's client -> lagging joints."""
import math

import mujoco
import numpy as np

from handover.episode import CONTROL_HZ, SUBSTEPS, Lag
from handover.eval import executor
from handover.eval.stages import StageTracker
from handover.judge import LIFTED_M
from handover.realism import ROBOT_CAMERAS, ImagePipeline
from handover.record import STREAMS, Cameras
from handover.world import ARM_JOINTS, BOTTLE, GRIPPER_JOINT, STATE_NAMES


class Observation:
    """The three camera images and the 16 joints, prepared as for the training set. Nothing else of the sim."""

    def __init__(self, episode, config, values, gains, seed, prepare):
        """prepare: vla_bin's (prepare_head, prepare_wrist)."""
        self.model, self.data = episode.model, episode.data
        self.cameras = Cameras(episode.model, config)
        self.pipes = {c: ImagePipeline(config["look"][c], (gains or {}).get(c), values, c, seed) for c in ROBOT_CAMERAS}
        self.prepare_head, self.prepare_wrist = prepare
        self.addresses = [episode.model.joint(n).qposadr[0] for n in STATE_NAMES]

    def state(self):
        return np.array(self.data.qpos[self.addresses], np.float32)

    def images(self):
        out = {}
        for camera in ROBOT_CAMERAS:
            frame = self.pipes[camera](self.cameras.render(self.data, camera))
            prepare = self.prepare_head if camera == "head_cam" else self.prepare_wrist
            out[STREAMS[camera]] = prepare(np.ascontiguousarray(frame))
        return out

    def close(self):
        self.cameras.close()


class Body:
    """The sim joints following a 16-value command, each with a dead time and a first-order lag."""

    def __init__(self, episode, condition, start):
        self.episode = episode
        tau = [condition["arm_tau_s"]] * 7 + [condition["gripper_tau_s"]]
        self.lags = {side: Lag(start[i * 8:i * 8 + 8], tau, condition["delay_s"]) for i, side in enumerate("lr")}
        self.targets = {side: [episode.model.actuator(n).id for n in ARM_JOINTS[side] + [GRIPPER_JOINT[side]]]
                        for side in "lr"}

    def step(self, command):
        """One control period (1 / CONTROL_HZ s) of physics with `command` held."""
        model, data = self.episode.model, self.episode.data
        for i, side in enumerate("lr"):
            data.ctrl[self.targets[side]] = self.lags[side](command[i * 8:i * 8 + 8])
        mujoco.mj_step(model, data, nstep=SUBSTEPS)


def rollout(episode, observation, policy, condition, settings):
    """Run one episode. Returns (result, log).

    policy(images, state, step) -> (chunk H x 16, n_action_steps). settings: fps, latency_ticks, time_limit_s,
    settle_after_s. The judge and the stage tracker only watch: the policy and the client never read them."""
    queue_class, vla_bin, vla_io = executor.real()
    model, data, fps = episode.model, episode.data, settings["fps"]
    mujoco.mj_step(model, data, nstep=CONTROL_HZ * SUBSTEPS // 3)  # let the items settle, as Episode.run does
    start = data.ctrl[[model.actuator(n).id for n in STATE_NAMES]].astype(np.float32)
    arms = executor.SimArms(observation.state, start, vla_io.JOINT_LIMITS, STATE_NAMES)
    body = Body(episode, condition, start)
    client = executor.make_run(vla_bin, arms, condition, fps)
    loop = executor.ChunkLoop(queue_class(condition["execute_steps"]),
                              lambda step: policy(observation.images(), observation.state(), step),
                              settings["latency_ticks"])
    tracker, bottle = StageTracker(), model.body(BOTTLE).id
    log = {"qpos": [], "state": [], "command": []}
    clock = {"sub": 0}

    def advance(command):
        for _ in range(CONTROL_HZ // fps):
            body.step(command)
            clock["sub"] += 1
            episode.t = clock["sub"] / CONTROL_HZ
            seen = episode.observer(episode.t)
            episode.judge.update(seen)
            tracker.update(seen, float(data.xmat[bottle][8]), seen["bottom_m"] > LIFTED_M)

    def record():
        log["qpos"].append(data.qpos.astype(np.float32))
        log["state"].append(observation.state())
        log["command"].append(arms.command.copy())

    ended = "time_limit"
    with executor.speed_limits(vla_bin, condition["speed_cut"]):
        for _ in range(math.ceil(settings["time_limit_s"] * fps)):
            record()
            action = loop.tick()
            if action is not None:
                try:
                    client.act(action)
                except vla_bin.JumpTooBig as exc:
                    ended = f"jump: {exc}"
                    break
            advance(arms.command)
            if client.stop.is_set():
                ended = "release" if "dropped the bottle" in client.done_reason else "still"
                break
    stopped_s = episode.t
    arms.hold()
    for _ in range(math.ceil(settings["settle_after_s"] * fps)):
        record()
        advance(arms.command)
    verdict = episode.judge.verdict()
    result = {**tracker.result(verdict), "reason": verdict["reason"], "ended": ended, "stopped_s": round(stopped_s, 2),
              "events": verdict["events"], "requests": loop.requests, "actions": client.sent,
              "stale_dropped": loop.queue.dropped_stale}
    return result, {k: np.array(v, np.float32) for k, v in log.items()}
