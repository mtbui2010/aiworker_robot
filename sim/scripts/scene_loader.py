"""Load a workshop scene: compile the MJCF, add the cameras the robot model lacks, set a ready pose.

Shared by render_scene.py, scene_server.py and tests/test_scenes.py. Needs only mujoco (no ROS).
"""
import os
from pathlib import Path

import mujoco

SIM_DIR = Path(__file__).resolve().parents[1]      # the sim/ folder
SCENE_DIR = SIM_DIR / "scenes"
GRASPABLE_PREFIX = "pick_"                         # scene convention: bodies named pick_* can be lifted
ROBOT_ROOT_BODY = "arm_base_link"                  # the robot model's torso body (lift joint is on it)
# The SG2 model stands on a swerve base with a free joint; the scenes weld it like the BG2's "base: fixed" (sim/models.yaml).
BASE_FREE_JOINT = "floating_base"                  # the free joint a model gives its base (BG2 has none)
BASE_BODY = "base_link"                            # the body that carries it
BASE_WELD_Z = 0.0033                               # m: where the free base came to rest on the floor (6 s run of mujoco 3.17)
# The menagerie MJCF mounts the SG2 torso at x = 0.0055; the robot's URDF (the model of the motion service, so of every tool pose)
# has the lift joint origin at x = -0.0199 (profile/ffw_sg2/ffw_sg2_follower.urdf:646). Left as it is, the hands stand 25.4 mm
# ahead of where the service believes (measured by comparing the forward kinematics of both on three poses) and a grasp misses.
TORSO_X_OF_URDF = -0.0199                          # m: the torso's x in base_link, as the URDF has it

# Cameras added to the robot bodies (the model has none). Poses are assumptions, not measured on a robot:
# name -> (parent body, position in the parent frame, xyaxes of the camera in the parent frame).
# A MuJoCo camera looks along its own -z axis.
ROBOT_CAMERAS = {
    "head_cam": ("head_link2", (0.06, 0.0, 0.03), (0, -1, 0, 0, 0, 1)),            # looks along the body +x
    "wrist_l_cam": ("arm_l_link7", (0.11, 0.0, -0.07), (1, 0, 0, 0, 1, 0)),        # looks along the gripper (body -z)
    "wrist_r_cam": ("arm_r_link7", (0.11, 0.0, -0.07), (1, 0, 0, 0, 1, 0)),
}

# Ready pose: arms folded forward above table height, head tilted down. Joint name -> radians (lift in metres).
# The lift keeps every gripper clear of every scene (tests/test_start_clearance.py): -0.30 put them in the bench.
READY_POSE = {
    "lift_joint": -0.10, "head_joint1": 0.45,
    "arm_l_joint1": 0.0, "arm_l_joint2": 0.15, "arm_l_joint4": -1.3,
    "arm_r_joint1": 0.0, "arm_r_joint2": -0.15, "arm_r_joint4": -1.3,
}


def list_scenes():
    """Names of the scene files (without the .xml); files starting with _ are shared parts."""
    return sorted(p.stem for p in SCENE_DIR.glob("*.xml") if not p.name.startswith("_"))


def models_available():
    """True when the downloaded robot model folder exists (sim/scripts/fetch_models.sh)."""
    return (SIM_DIR / "third_party/robotis_mujoco_menagerie/robotis_ffw/ffw_bg2.xml").is_file()


def _add_robot_cameras(spec):
    for name, (body, pos, xyaxes) in ROBOT_CAMERAS.items():
        spec.body(body).add_camera(name=name, pos=list(pos), xyaxes=list(xyaxes), fovy=60)


def _apply_pose(model, data, pose):
    for joint, value in pose.items():
        data.qpos[model.joint(joint).qposadr[0]] = value
        act = [i for i in range(model.nu) if model.actuator_trnid[i, 0] == model.joint(joint).id]
        for i in act:
            data.ctrl[i] = value                    # position actuator holds the pose
    mujoco.mj_forward(model, data)


def _compensate_gravity(body):
    """Cancel gravity on `body` and everything it carries, as the motor controllers do (assumed ideal)."""
    body.gravcomp = 1.0
    child = body.first_body()
    while child:
        _compensate_gravity(child)
        child = body.next_body(child)


def _weld_base(spec):
    """Weld a model whose base has a free joint (the SG2): the base stays where it rests on the floor.

    The welded base is a MOCAP body: it does not move by itself (no joint, same pose as before), but a link that drives the
    base writes its pose to data.mocap_pos / mocap_quat (aiworker_robot/real/mujoco_base.py), and the whole robot follows."""
    if spec.joint(BASE_FREE_JOINT) is None:
        return
    spec.delete(spec.joint(BASE_FREE_JOINT))
    spec.body(BASE_BODY).pos = [0.0, 0.0, BASE_WELD_Z]
    spec.body(BASE_BODY).mocap = True  # movable by the link, still where it was until it is moved


def _align_torso_to_urdf(spec):
    """Put the SG2's torso (lift, head, arms) where the URDF has it: only a model with a free base is the SG2."""
    if spec.joint(BASE_FREE_JOINT) is None:  # the BG2's own model is what its tests and kinematics were made on
        return
    torso = spec.body(ROBOT_ROOT_BODY)
    torso.pos = [TORSO_X_OF_URDF, torso.pos[1], torso.pos[2]]


def compile_model(path, gravity_compensation=False):
    """The model of one scene file with what the robot model lacks: the cameras, a welded base, optionally no sag."""
    spec = mujoco.MjSpec.from_file(str(path))
    _align_torso_to_urdf(spec)  # before the weld: it looks for the free joint
    _weld_base(spec)
    _add_robot_cameras(spec)
    if gravity_compensation:
        _compensate_gravity(spec.body(ROBOT_ROOT_BODY))
    return spec.compile()


def load_scene(name, pose=READY_POSE, gravity_compensation=False):
    """Return (model, data) for scene `name` with robot cameras added and the ready pose applied.

    gravity_compensation holds the robot's own weight (motion needs it: without it the arms sag below their
    targets); what a hand carries still weighs on the arm."""
    path = SCENE_DIR / f"{name}.xml"
    if not path.is_file():
        raise FileNotFoundError(f"unknown scene {name!r}; have {list_scenes()}")
    model = compile_model(path, gravity_compensation)
    data = mujoco.MjData(model)
    _apply_pose(model, data, pose)
    return model, data


def step(model, data, n=1):
    """Advance the simulation n steps."""
    for _ in range(n):
        mujoco.mj_step(model, data)


def graspable_bodies(model):
    """Names of the bodies a robot may pick up (pick_* convention) with their masses in kg."""
    out = {}
    for i in range(model.nbody):
        name = model.body(i).name
        if name.startswith(GRASPABLE_PREFIX):
            out[name] = float(model.body_subtreemass[i])
    return out


def camera_names(model):
    return [model.camera(i).name for i in range(model.ncam)]


def render(model, data, camera="overview", width=960, height=720):
    """Render one RGB frame (uint8 array) headless; the caller sets MUJOCO_GL before importing mujoco."""
    renderer = mujoco.Renderer(model, height=height, width=width)
    try:
        renderer.update_scene(data, camera=camera)
        return renderer.render()
    finally:
        renderer.close()


class CachedRenderer:
    """Like render(), but keeps one mujoco.Renderer per frame size: creating one takes ~200 ms, a frame ~1 ms (measured, EGL).

    Call it from ONE thread only: the GL context belongs to the thread that created it. Same pixels as render()."""

    def __init__(self, model):
        self.model = model
        self._renderers = {}  # (width, height) -> mujoco.Renderer

    def render(self, data, camera="overview", width=960, height=720):
        """One RGB frame (uint8 array) of `camera`."""
        key = (width, height)
        if key not in self._renderers:
            self._renderers[key] = mujoco.Renderer(self.model, height=height, width=width)
        renderer = self._renderers[key]
        renderer.update_scene(data, camera=camera)
        return renderer.render()

    def close(self):
        for renderer in self._renderers.values():
            renderer.close()
        self._renderers = {}


def default_gl():
    """Pick the GL backend: keep the caller's MUJOCO_GL, else egl."""
    return os.environ.setdefault("MUJOCO_GL", "egl")
