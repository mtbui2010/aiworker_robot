"""Damped least-squares IK of one arm for the grasp point between the fingers, biased towards a posture."""
import mujoco
import numpy as np

from handover.world import ARM_JOINTS

DAMPING, POSTURE_GAIN, ROT_WEIGHT = 0.03, 0.05, 0.3


class ArmIK:
    """Works on its own MjData, so solving never moves the simulation."""

    def __init__(self, model, side, grasp_point, base_qpos):
        self.model, self.data = model, mujoco.MjData(model)
        self.data.qpos[:] = base_qpos  # the lift and head where the episode has them
        self.body = model.body(f"arm_{side}_link7").id
        self.offset = np.asarray(grasp_point, float)
        joints = [model.joint(name) for name in ARM_JOINTS[side]]
        self.qadr = [j.qposadr[0] for j in joints]
        self.dofs = [j.dofadr[0] for j in joints]
        self.low = np.array([j.range[0] for j in joints])
        self.high = np.array([j.range[1] for j in joints])

    def pose(self, q):
        """(grasp point, link7 rotation) of the joint values q."""
        self.data.qpos[self.qadr] = q
        mujoco.mj_kinematics(self.model, self.data)
        mujoco.mj_comPos(self.model, self.data)
        rot = self.data.xmat[self.body].reshape(3, 3).copy()
        return self.data.xpos[self.body] + rot @ self.offset, rot

    def solve(self, pos, rot, start, posture=None, steps=60):
        """(q, position error m, rotation error rad) for the grasp point at pos with link7 at rot."""
        q = np.array(start, float)
        posture = q.copy() if posture is None else np.asarray(posture, float)
        jacp, jacr = np.zeros((3, self.model.nv)), np.zeros((3, self.model.nv))
        for _ in range(steps):
            point, current = self.pose(q)
            error = np.r_[pos - point, ROT_WEIGHT * rotation_vector(rot @ current.T)]
            if np.linalg.norm(error[:3]) < 5e-4 and np.linalg.norm(error[3:]) < 2e-3:
                break
            mujoco.mj_jac(self.model, self.data, jacp, jacr, point, self.body)
            jac = np.vstack([jacp[:, self.dofs], ROT_WEIGHT * jacr[:, self.dofs]])
            inverse = jac.T @ np.linalg.inv(jac @ jac.T + DAMPING ** 2 * np.eye(6))
            step = inverse @ error + (np.eye(7) - inverse @ jac) @ (POSTURE_GAIN * (posture - q))
            q = np.clip(q + step, self.low, self.high)
        point, current = self.pose(q)
        return q, float(np.linalg.norm(pos - point)), float(np.linalg.norm(rotation_vector(rot @ current.T)))


def rotation_vector(mat):
    quat = np.zeros(4)
    mujoco.mju_mat2Quat(quat, mat.reshape(9))
    out = np.zeros(3)
    mujoco.mju_quat2Vel(out, quat, 1.0)
    return out


def gripper_rotation(yaw, pitch=0.0, roll=0.0):
    """link7 rotation of a hand whose fingers point to (yaw, pitch); they close horizontally unless rolled about that line."""
    approach = np.array([np.cos(pitch) * np.cos(yaw), np.cos(pitch) * np.sin(yaw), np.sin(pitch)])
    z = -approach                                    # the fingers point along -z of link7
    y = np.array([-np.sin(yaw), np.cos(yaw), 0.0])   # the finger closing axis stays horizontal
    y = y * np.cos(roll) + np.cross(y, z) * np.sin(roll)
    return np.column_stack([np.cross(y, z), y, z]), approach


def slerp(a, b, s):
    """Rotation a fraction s of the way from a to b."""
    angle = rotation_vector(b @ a.T)
    norm = np.linalg.norm(angle)
    if norm < 1e-9:
        return a
    axis, theta = angle / norm, norm * s
    k = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    return (np.eye(3) + np.sin(theta) * k + (1 - np.cos(theta)) * k @ k) @ a
