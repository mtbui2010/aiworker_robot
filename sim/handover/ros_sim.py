"""The hand-over scene served like the SG2 itself, so that the agent's `vla_bin` skill runs on it unchanged.

It is the same motion service as `python -m aiworker_robot.real --link mujoco` (RealApi, the safety layer, robot_body's ROS bridge)
with the hand-over scene in it, plus what that sim lacks for `vla_bin`:
  * the head picture also on the ZED `left` topic the skill reads;
  * the arm controllers' `leader` command topics the skill publishes to;
  * the fitted first-order lag of the real joints (handover/eval/eval.json);
  * the calibrated cameras of the hand-over scene, at the recorded sizes and with its image look.
The judge watches the true state and writes its verdict to --verdict only: no HTTP route or ROS topic carries it.

  python sim/handover/ros_sim.py --port 22021 --seed 90000 --verdict verdict.json --scratch DIR [--gpu]

ROS needs rclpy (a ROS 2 container). HANDOVER_SCENE=room picks the measured room look.
"""
import argparse
import copy
import json
import math
import os
import signal
import sys
import threading
import time
from dataclasses import replace
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[1])]  # sim/ (the package handover) and the repo

from handover import gl  # noqa: E402

OVERVIEW_CAMERA = "overview"
HEAD_CAMERA = "head_cam"
HEAD_LEFT = "head_left"       # the ZED's left picture: the calibrated head camera of the scene under the topic vla_bin reads
STREAMED_S = 0.1              # s: a command point this short is one of a stream (vla_bin, teleop): the joint lag acts on it
RENDER_HZ = 15.0              # the rate of the training data; the bridge publishes at the profile's camera rate
JUDGE_HZ = 30                 # the judge looks as often as in the closed-loop evaluation
VERDICT_EVERY_S = 0.5


def condition_lags(name, path=HERE / "eval" / "eval.json"):
    """{joint: time constant s} of the arm joints and grippers, from a condition of eval.json."""
    from handover.world import ARM_JOINTS, GRIPPER_JOINT
    condition = json.loads(Path(path).read_text())["conditions"][name]
    lags = {}
    for side in "lr":
        lags.update({joint: condition["arm_tau_s"] for joint in ARM_JOINTS[side]})
        lags[GRIPPER_JOINT[side]] = condition["gripper_tau_s"]
    return lags


class HandoverWorld:
    """What MujocoLink steps and the service reads: one hand-over episode, its cameras rendered in their own thread."""

    name, base_name = "handover", "base_link"

    def __init__(self, episode, config, values=None, gains=None, seed=0):
        self.episode, self.config = episode, config
        self.model, self.data = episode.model, episode.data
        self.lock = threading.RLock()  # guards `data`
        self.referee = None            # called after every physics step, under the lock
        self._values, self._gains, self._seed = values or {}, gains or {}, seed
        self._frames = {}              # {camera: (H, W, 3) uint8} of the newest render
        self._stop, self._thread = threading.Event(), None

    # ----- the physics -----
    def step(self, count=1):
        import mujoco
        with self.lock:
            for _ in range(count):
                mujoco.mj_step(self.model, self.data)
                if self.referee:
                    self.referee()

    def now(self):
        with self.lock:
            return float(self.data.time)

    # ----- the pictures -----
    def camera_names(self):
        from handover.realism import ROBOT_CAMERAS
        return [*ROBOT_CAMERAS, OVERVIEW_CAMERA]

    def start_rendering(self, hz=RENDER_HZ, wait_s=60.0):
        ready = threading.Event()
        self._thread = threading.Thread(target=self._render, args=(1.0 / hz, ready), daemon=True, name="handover-render")
        self._thread.start()
        if not ready.wait(wait_s) or not self._frames:
            raise RuntimeError("the hand-over cameras did not render")

    def _render(self, period_s, ready):
        """The GL context lives in this thread; every round renders one instant (a copy of the data)."""
        from handover.realism import ROBOT_CAMERAS, ImagePipeline
        from handover.record import Cameras
        cameras = Cameras(self.model, self.config)
        pipes = {c: ImagePipeline(self.config["look"][c], self._gains.get(c), self._values, c, self._seed) for c in ROBOT_CAMERAS}
        try:
            while not self._stop.is_set():
                started = time.monotonic()
                with self.lock:
                    instant = copy.copy(self.data)
                frames = {}
                for camera in self.camera_names():
                    picture = cameras.render(instant, camera)
                    frames[camera] = pipes[camera](picture) if camera in pipes else picture.copy()
                self._frames = frames
                ready.set()
                self._stop.wait(max(0.0, period_s - (time.monotonic() - started)))
        finally:
            ready.set()
            cameras.close()

    def rgb(self, camera):
        """The newest (H, W, 3) picture, or None for a camera the scene does not have."""
        return self._frames.get(HEAD_CAMERA if camera == HEAD_LEFT else camera)

    def frame(self, camera):
        from robot_body.unified.capabilities.camera import CameraFrame
        picture = self.rgb(camera)
        if picture is None:
            raise KeyError(camera)
        return CameraFrame(camera, picture.shape[1], picture.shape[0], "rgb8", picture.tobytes(), self.now())

    def rgbd(self, camera):
        raise KeyError(camera)  # no depth: vla_bin and the dashboard's colour tiles need none

    def items(self):
        return {}  # where the bottle and the box are is the sim's own truth, not served to the agent

    def close(self):
        self._stop.set()
        if self._thread:
            self._thread.join(10.0)


class Referee:
    """Judge and stage counter of one run; the result goes to a file only."""

    def __init__(self, episode, path, extra=None):
        from handover.eval.stages import StageTracker
        from handover.world import BOTTLE
        self.episode, self.path, self.extra = episode, Path(path), extra or (lambda: {})
        self.tracker, self.bottle = StageTracker(), episode.model.body(BOTTLE).id
        self._look_at, self._write_at = 0.0, 0.0

    def __call__(self):
        from handover.judge import LIFTED_M
        t = float(self.episode.data.time)
        if t < self._look_at:
            return
        self._look_at = t + 1.0 / JUDGE_HZ - 1e-9
        seen = self.episode.observer(t)
        self.episode.judge.update(seen)
        self.tracker.update(seen, float(self.episode.data.xmat[self.bottle][8]), seen["bottom_m"] > LIFTED_M)
        if t >= self._write_at:
            self._write_at = t + VERDICT_EVERY_S
            self.write()

    def write(self):
        verdict = self.episode.judge.verdict()
        out = {"sim_time": round(float(self.episode.data.time), 2), **self.tracker.result(verdict),
               "reason": verdict["reason"], "events": verdict["events"], **self.extra()}
        temporary = self.path.with_name(self.path.name + ".tmp")
        temporary.write_text(json.dumps(out, indent=1))
        temporary.replace(self.path)


def make_link(profile, world, lags, rate=1.0):
    """MujocoLink over the hand-over world: no base, the evaluation's physics, the fitted lag on arms and grippers."""
    from aiworker_robot.real.mujoco_link import TICK_S, MujocoLink

    class HandoverLink(MujocoLink):
        def __init__(self):
            super().__init__(replace(profile, lidars={}), scene=world.name, rate=rate)  # the robot does not drive here
            self._lagged = {name: self._hold[name] for name in lags}
            self._gain = {name: 1.0 - math.exp(-TICK_S / tau) if tau > 0 else 1.0 for name, tau in lags.items()}
            self._streamed = {}  # {joint: target of the newest streamed point}

        def _make_world(self, scene, ready):
            return world

        def _trim_friction(self):
            pass  # keep the physics the policy was evaluated in

        def send_trajectory(self, controller, joints, points):
            goal = super().send_trajectory(controller, joints, points)
            with self.world.lock:
                if goal.duration_s <= STREAMED_S + 1e-6 and goal.wait(0) is None:
                    self._streamed.update(goal.final)
                else:
                    self._forget(goal)
            return goal

        def cancel_goal(self, goal, message):
            with self.world.lock:
                super().cancel_goal(goal, message)
                self._forget(goal)

        def _follow(self, goal, elapsed):
            super()._follow(goal, elapsed)
            if goal.wait(0) is not None:
                self._forget(goal)  # it ended: the hold states where the joints are to stay

        def _forget(self, goal):
            for name in goal.joints:
                self._streamed.pop(name, None)

        def _command_servos(self):
            for name, target in self._hold.items():
                if name in self._lagged:
                    # a streamed point is aimed at directly: the lag was fitted from "target sent" to "joint measured"
                    aim = self._streamed.get(name, target)
                    self._lagged[name] += self._gain[name] * (aim - self._lagged[name])
                    target = self._lagged[name]
                self.world.data.ctrl[self._indices[name][1]] = target

    return HandoverLink()


def sim_body(profile_name="ffw_sg2"):
    """The profile body the bridge publishes: the sim's overview camera and the head picture on the ZED `left` topic too."""
    from aiworker_robot import profile as facts
    from aiworker_robot.real.sim_ros_backend import with_overview_camera
    from aiworker_robot.skills.vla_bin import CONFIG
    from robot_body.profile.schema import CameraSpec, Fact

    body = with_overview_camera(facts.load_body(profile_name))
    topic = CONFIG["cameras"]["head"].removesuffix("/compressed")
    ref = "aiworker_robot/skills/vla_bin.py CONFIG cameras (the training data was recorded from the ZED left image)"
    left = CameraSpec(HEAD_LEFT, Fact(topic, "sourced", ref), Fact([672, 376], "assumed", ref))
    return replace(body, cameras=tuple(body.cameras) + (left,))


def make_backend(link, estop):
    from aiworker_robot.real.sim_ros_backend import MujocoSimBackend

    class HandoverBackend(MujocoSimBackend):
        def camera_rgb(self, camera):
            return self.link.sim_world().rgb(camera)

        def camera_depth(self, camera):
            return None

    return HandoverBackend(link, estop)


def take_leader_topics(bridge):
    """Subscribe the topics vla_bin publishes to, checked like every controller command (limits, e-stop)."""
    from aiworker_robot.skills._vla_io import COMMAND_TOPICS, SIDE_JOINTS
    from robot_body.simros import contract

    for side, topic in COMMAND_TOPICS.items():
        controller = next(c.controller for c in bridge.commands if SIDE_JOINTS[side][0] in c.joints)
        bridge.transport.create_subscription(topic, contract.JOINT_TRAJECTORY,
                                             lambda message, name=controller: bridge.on_trajectory(name, message))


def build_episode(seed, scratch):
    """(episode, config, values, gains) of an evaluation seed, the same scene handover/eval uses."""
    from handover.eval import scenes
    return scenes.build(scenes.eval_scene(seed), Path(scratch))


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", type=int, required=True, help="port of the motion service (loopback)")
    parser.add_argument("--seed", type=int, required=True, help="scene of handover.sampling (the evaluation uses 90000..)")
    parser.add_argument("--verdict", required=True, help="file the judge writes; nothing else tells the result")
    parser.add_argument("--scratch", required=True, help="folder for the recoloured table pictures and the e-stop latch")
    parser.add_argument("--condition", default="as_run", help="condition of eval.json that gives the joint lags")
    parser.add_argument("--gpu", action="store_true", help="render on the GPU (default: CPU, like the training data)")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    gl.setup(gpu=args.gpu)
    from aiworker_robot.real.__main__ import SIM_KINEMATICS, _factory
    from aiworker_robot.real.api import RealApi
    from aiworker_robot.real.profile import load_real_profile
    from aiworker_robot.real.safety import SafetyConfig
    from aiworker_robot.real.service import RealService
    from aiworker_robot.real.sim_ros_backend import _own_node, estop_of, stop_sim_ros
    from aiworker_robot.service import SceneWorld
    from robot_body.simros import start_ros_sim

    scratch = Path(args.scratch)
    (scratch / "latch").mkdir(parents=True, exist_ok=True)
    episode, config, values, gains = build_episode(args.seed, scratch / "pictures")
    world = HandoverWorld(episode, config, values, gains, args.seed)
    world.start_rendering()
    profile = load_real_profile("ffw_sg2")
    link = make_link(profile, world, condition_lags(args.condition))
    api = RealApi(profile, link, SafetyConfig(), _factory(SIM_KINEMATICS)(profile), scratch / "latch", name="mujoco")
    service = RealService(api, "127.0.0.1", args.port, SceneWorld(world, world.name, profile.name))
    status, bridge = start_ros_sim(sim_body(), make_backend(link, estop_of(api)), env=os.environ, node_factory=_own_node)
    print(status.line(), flush=True)
    if bridge is None:
        raise SystemExit("the hand-over sim needs ROS: vla_bin reads and commands it through topics")
    take_leader_topics(bridge)
    referee = Referee(episode, args.verdict, extra=lambda: {
        "seed": args.seed, "look": config.get("scene_look", "photo"), "condition": args.condition,
        "commands_applied": bridge.counters["applied"], "commands_rejected": bridge.counters["rejected"]})
    with world.lock:
        world.referee = referee
    print("hand-over sim: seed %d, look %s, service http://127.0.0.1:%d, DISARMED"
          % (args.seed, config.get("scene_look", "photo"), service.port), flush=True)
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    try:
        service.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        referee.write()
        stop_sim_ros(bridge)
        service.close()
        api.close()
        world.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
