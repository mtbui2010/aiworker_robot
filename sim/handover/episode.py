"""Run one episode: the expert commands, physics runs, the judge observes; 15 Hz samples are recorded.

Contact physics only: nothing welds or moves the bottle, and there is no grasp aid.
"""
import mujoco
import numpy as np

from handover.expert import Expert
from handover.judge import Judge
from handover.world import (
    ARM_JOINTS,
    BOTTLE,
    BOX,
    FINGERS,
    GRIPPER_JOINT,
    STATE_NAMES,
    build_model,
    set_start,
)

CONTROL_HZ, RECORD_HZ, SUBSTEPS = 30, 15, 20  # commands, saved samples, physics steps per command
BODY_JOINTS = ["lift_joint", "head_joint1", "head_joint2"]


class Observer:
    """What the judge sees of the true sim state."""

    def __init__(self, model, data, bottle_cfg, table_z):
        self.model, self.data, self.cfg, self.table_z = model, data, bottle_cfg, table_z
        geoms_of = lambda names: {g for g in range(model.ngeom) if model.body(model.geom_bodyid[g]).name in names}  # noqa: E731
        self.bottle = geoms_of({BOTTLE})
        self.tables = {g for g in range(model.ngeom) if model.body(model.geom_bodyid[g]).name.startswith("table_")}
        self.fingers = {side: {"a": geoms_of(set(FINGERS[side][0])), "b": geoms_of(set(FINGERS[side][1]))} for side in "lr"}
        self.velocity = model.body(BOTTLE).dofadr[0]

    def __call__(self, t):
        touched = set()
        for i in range(self.data.ncon):
            a, b = self.data.contact[i].geom1, self.data.contact[i].geom2
            if a in self.bottle or b in self.bottle:
                touched.add(b if a in self.bottle else a)
        body, box = self.data.body(BOTTLE), self.data.body(BOX)
        axis = body.xmat.reshape(3, 3)[:, 2]
        height = self.cfg["body_height_m"] + self.cfg["neck_height_m"] + self.cfg["cap_height_m"]
        rim = self.cfg["body_radius_m"] * np.sqrt(max(0.0, 1 - axis[2] ** 2))
        centre = body.xpos + axis * height / 2
        return {"t": t, "table": bool(touched & self.tables),
                "left": {k for k, geoms in self.fingers["l"].items() if touched & geoms},
                "right": {k for k, geoms in self.fingers["r"].items() if touched & geoms},
                "bottom_m": float(min(body.xpos[2], body.xpos[2] + axis[2] * height) - rim - self.table_z),
                "centre_box": (box.xmat.reshape(3, 3).T @ (centre - box.xpos)).tolist(),
                "bottle_xyz": centre.tolist(),
                "speed": float(np.linalg.norm(self.data.qvel[self.velocity:self.velocity + 3]))}


class Lag:
    """What the real joints do with a command: a dead time, then a first-order approach (config "control")."""

    def __init__(self, start, tau, delay_s):
        self.value = np.array(start, float)
        self.queue = [self.value.copy()] * int(round(delay_s * CONTROL_HZ))
        self.gain = 1.0 - np.exp(-1.0 / (CONTROL_HZ * np.asarray(tau, float))) if np.all(np.asarray(tau) > 0) else 1.0

    def __call__(self, command):
        self.queue.append(np.array(command, float))
        self.value = self.value + self.gain * (self.queue.pop(0) - self.value)
        return self.value


class Episode:
    def __init__(self, config, bottle_xy, box_pose, textures=None, table_height=None, shift=None, tune=None):
        self.config, self.bottle_xy, self.box_pose = config, list(bottle_xy), list(box_pose)
        self.table_z = config["table"]["height_m"] if table_height is None else table_height
        self.model = build_model(config, bottle_xy, box_pose, textures, self.table_z, shift)
        self.model.opt.timestep = 1.0 / (CONTROL_HZ * SUBSTEPS)
        if tune:
            tune(self.model)  # randomisation of lights etc.
        self.data = mujoco.MjData(self.model)
        set_start(self.model, self.data, config, config["task"]["arm_seeds"])
        self.observer = Observer(self.model, self.data, config["bottle"], self.table_z)
        self.judge = Judge(config["box"]["size_m"], config["box"]["wall_m"])
        self.log = {"t": [], "state": [], "action": [], "body": [], "bottle": [], "stage": []}
        self.stages = []  # (name, start time)
        self.lags = {}
        self.t = 0.0

    def _sample(self, expert, obs, stage):
        qpos = lambda name: self.data.qpos[self.model.joint(name).qposadr[0]]  # noqa: E731
        self.log["t"].append(self.t)
        self.log["state"].append([qpos(n) for n in STATE_NAMES])
        self.log["action"].append([*expert.left.q, expert.left.grip, *expert.right.q, expert.right.grip])
        self.log["body"].append([qpos(n) for n in BODY_JOINTS])
        self.log["bottle"].append(obs["bottle_xyz"])
        self.log["stage"].append(stage)

    def _command(self, expert):
        """The actuators follow the command as late as the real joints do; the command itself is what is recorded."""
        cfg = self.config["control"]
        for side, hand in (("l", expert.left), ("r", expert.right)):
            command = [*hand.q, hand.grip]
            if side not in self.lags:
                tau = [cfg["arm_tau_s"]] * 7 + [cfg["gripper_tau_s"]]
                self.lags[side] = Lag(command, tau, cfg["delay_s"])
            for name, value in zip(ARM_JOINTS[side] + [GRIPPER_JOINT[side]], self.lags[side](command)):
                self.data.ctrl[self.model.actuator(name).id] = value

    def run(self, on_sample=None, stop_after=None):
        """Play every stage; on_sample(self) is called at RECORD_HZ. Returns the judge's verdict."""
        mujoco.mj_step(self.model, self.data, nstep=CONTROL_HZ * SUBSTEPS // 3)  # let the items settle
        expert = Expert(self.config, self.model, self.data, self.data.body(BOTTLE).xpos[:2].copy(), self.box_pose, self.table_z)
        self.expert, ticks = expert, 0
        obs = self.observer(self.t)
        for name, seconds, setup in expert.stages():
            setup()
            self.stages.append((name, round(self.t, 3)))
            steps = max(1, round(seconds * CONTROL_HZ))
            for k in range(1, steps + 1):
                if ticks % (CONTROL_HZ // RECORD_HZ) == 0:
                    self._sample(expert, obs, name)
                    if on_sample:
                        on_sample(self)
                expert.left.tick(k / steps)
                expert.right.tick(k / steps)
                self._command(expert)
                mujoco.mj_step(self.model, self.data, nstep=SUBSTEPS)
                ticks += 1
                self.t = ticks / CONTROL_HZ
                obs = self.observer(self.t)
                self.judge.update(obs)
            if stop_after == name:
                break
        return self.judge.verdict()

    def arrays(self):
        out = {k: np.array(v) for k, v in self.log.items() if k != "stage"}
        out["stage"] = np.array(self.log["stage"])
        return out
