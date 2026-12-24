"""scene_state.npz: what another renderer needs to redraw an episode frame by frame (no physics there).

One row per saved frame (15 Hz), aligned with streams.npz and the videos. World frame: MuJoCo's (z up, x forward of
the robot, origin at the robot's base on the floor). Quaternions are (w, x, y, z). Lengths in metres, angles in rad.

  t               (T,)        seconds from the start of the episode
  joint_names     (N,)        every robot joint: wheels, lift, head, both arms, all four joints of both grippers
  joint_pos       (T, N)      their positions
  body_names      (B,)        arm_base_link and head_link2, arm_l_link7, arm_r_link7 (camera parents), pick_bottle, box
  body_pose       (T, B, 7)   position + quaternion of each
  camera_names    (C,)        head_cam, wrist_l_cam, wrist_r_cam, overview
  camera_pose     (T, C, 7)   position + quaternion in the MuJoCo/OpenGL convention: x right, y up, looking along -z
  camera_fovy_deg (C,)        vertical field of view; pinhole, no distortion, principal point at the image centre
  camera_size     (C, 2)      width, height
  static_json     str         what does not move: table outlines and height, box and bottle sizes, clutter poses (with
                              this episode's shifts), the randomisation values drawn, the base pose
The bottle's origin is the centre of its bottom and its axis is +z; the box's origin is the centre of its underside.
"""
import json

import mujoco
import numpy as np

from handover.world import BOTTLE, BOX

BODIES = ("arm_base_link", "head_link2", "arm_l_link7", "arm_r_link7", BOTTLE, BOX)
FILE = "scene_state.npz"


class SceneState:
    """Collects the state at every saved frame; call it with the episode."""

    def __init__(self, model, config, values):
        self.model = model
        joints = [j for j in range(model.njnt) if model.jnt_type[j] != mujoco.mjtJoint.mjJNT_FREE]
        self.joint_names = [model.joint(j).name for j in joints]
        self.qadr = [model.jnt_qposadr[j] for j in joints]
        self.bodies = [model.body(n).id for n in BODIES]
        self.cameras = list(config["cameras"])
        self.cam_ids = [model.camera(n).id for n in self.cameras]
        self.sizes = [config["cameras"][n]["size"] for n in self.cameras]
        self.static = {"table": config["table"], "box": config["box"], "bottle": config["bottle"],
                       "clutter": config["clutter"], "randomisation": values,
                       "base_link_pose": [*model.body("base_link").pos.tolist(), *model.body("base_link").quat.tolist()]}
        self.rows = {"t": [], "joint_pos": [], "body_pose": [], "camera_pose": []}

    def __call__(self, episode):
        data = episode.data
        mujoco.mj_kinematics(self.model, data)  # poses of exactly this state, not of the last physics sub-step
        mujoco.mj_camlight(self.model, data)
        self.rows["t"].append(episode.t)
        self.rows["joint_pos"].append(data.qpos[self.qadr].copy())
        self.rows["body_pose"].append([np.r_[data.xpos[b], data.xquat[b]] for b in self.bodies])
        poses = []
        for i in self.cam_ids:
            quat = np.zeros(4)
            mujoco.mju_mat2Quat(quat, data.cam_xmat[i])
            poses.append(np.r_[data.cam_xpos[i], quat])
        self.rows["camera_pose"].append(poses)

    def save(self, folder):
        np.savez_compressed(folder / FILE, joint_names=np.array(self.joint_names), body_names=np.array(BODIES),
                            camera_names=np.array(self.cameras), camera_size=np.array(self.sizes),
                            camera_fovy_deg=np.array([self.model.cam_fovy[i] for i in self.cam_ids]),
                            static_json=np.array(json.dumps(self.static)),
                            **{k: np.array(v) for k, v in self.rows.items()})
