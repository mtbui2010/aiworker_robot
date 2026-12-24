"""Put the sim in the state of one instant of a REAL demo: recorded joints, the box of that demo, the bottle where the
forward kinematics of the grasp says it was. Used to compare real and sim pictures and to calibrate the cameras.
"""
import mujoco
import numpy as np

from handover.world import (
    ARM_JOINTS,
    BOTTLE,
    BOX,
    GRIPPER_JOINT,
    quat_of,
    yaw_quat,
)


class Demo:
    """One recorded episode (read only)."""

    def __init__(self, folder):
        self.folder = folder
        z = np.load(folder / "streams.npz")
        self.t0 = z["state_t"][0]
        self.t, self.state, self.body = z["state_t"] - self.t0, z["state"], z["body"]
        self.frame_t = {cam: z[f"{cam}_t"] - self.t0 for cam in ("head", "wrist_l", "wrist_r")}
        closed = (self.state[:, 7] > 0.45).astype(int)
        edges = np.flatnonzero(np.diff(closed) == 1)
        self.t_left_grasp = float(self.t[edges[0]]) if len(edges) else None

    def at(self, t):
        """(16 joint values, 3 body values) at t seconds."""
        i = min(int(np.searchsorted(self.t, t)), len(self.t) - 1)
        return self.state[i], self.body[i]

    def frame_path(self, cam, t):
        index = int(np.argmin(np.abs(self.frame_t[cam] - t)))
        return self.folder / cam / f"{index:06d}.jpg"


def set_robot(model, data, state, body):
    for i, side in enumerate("lr"):
        for name, value in zip(ARM_JOINTS[side], state[i * 8:i * 8 + 7]):
            data.qpos[model.joint(name).qposadr[0]] = value
        gripper = state[i * 8 + 7]
        for k, sign in ((1, 1), (2, -1), (3, -1), (4, 1)):  # the finger linkage follows joint 1
            data.qpos[model.joint(f"gripper_{side}_joint{k}").qposadr[0]] = sign * gripper
        assert GRIPPER_JOINT[side] == f"gripper_{side}_joint1"
    for name, value in zip(("lift_joint", "head_joint1", "head_joint2"), body):
        data.qpos[model.joint(name).qposadr[0]] = value
    mujoco.mj_kinematics(model, data)


def _hand(model, data, side, grasp_point):
    body = model.body(f"arm_{side}_link7").id
    rot = data.xmat[body].reshape(3, 3).copy()
    return data.xpos[body] + rot @ grasp_point, rot


def bottle_pose(model, data, demo, t, grasp_point, table_z):
    """(bottom position, rotation) of the bottle at t: standing until the left grasp, then rigid in the left hand."""
    set_robot(model, data, *demo.at(demo.t_left_grasp + 0.2))
    point_g, rot_g = _hand(model, data, "l", grasp_point)
    approach = -rot_g[:2, 2] / np.linalg.norm(rot_g[:2, 2])
    bottom = np.array([*(point_g[:2] + 0.002 * approach), table_z])
    if t <= demo.t_left_grasp:
        return bottom, np.eye(3)
    set_robot(model, data, *demo.at(t))
    point, rot = _hand(model, data, "l", grasp_point)
    return point + rot @ rot_g.T @ (bottom - point_g), rot @ rot_g.T


def pose_scene(model, data, demo, t, config, box_pose, table_z):
    """Set everything to the demo's instant t (bottle held by the left hand only; meant for t before the handover)."""
    grasp = np.array(config["task"]["grasp_point_link7"])
    bottom, rot = bottle_pose(model, data, demo, t, grasp, table_z)
    set_robot(model, data, *demo.at(t))
    for name, pos, quat in ((BOTTLE, bottom, quat_of(rot)), (BOX, [box_pose[0], box_pose[1], table_z + 0.001],
                                                             yaw_quat(box_pose[2]))):
        adr = model.joint(model.body(name).jntadr[0]).qposadr[0]
        data.qpos[adr:adr + 3], data.qpos[adr + 3:adr + 7] = pos, quat
    mujoco.mj_forward(model, data)
