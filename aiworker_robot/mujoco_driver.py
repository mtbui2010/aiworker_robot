"""The AI Worker in MuJoCo: robot_body's unified MujocoDriver plus what this robot's sim needs.

The scene is compiled by sim/scripts/scene_loader.py (it adds the robot cameras and cancels the robot's own
weight, which the model file lacks), the robot starts in the declared `ready` pose, and the driver also tells
what the actuators were commanded to. It judges nothing: that is the API (aiworker_robot/service.py).
`backends.mujoco.scene` names a file of sim/scenes; SCENE=<name> picks another one.
"""
import copy
import hashlib
import math
import os
import sys
import time
from pathlib import Path

os.environ.setdefault('MUJOCO_GL', 'egl')  # headless rendering; set before mujoco is imported

from robot_body.unified.driver import ConnectionLost, DriverError, DriverInfo  # noqa: E402
from robot_body.unified.mujoco.driver import MujocoDriver  # noqa: E402
from robot_body.unified.mujoco.engine import mujoco  # noqa: E402
from robot_body.unified.mujoco.manifest import model_manifest  # noqa: E402
from robot_body.unified.mujoco.motion import Motion  # noqa: E402
from robot_body.unified.mujoco.sources import scene_hash  # noqa: E402

from aiworker_robot.scene_files import scene_sources  # noqa: E402

SIM_SCRIPTS = Path(__file__).resolve().parents[1] / 'sim' / 'scripts'
STALL_S = 10.0  # wall seconds without a new sim time before the state counts as lost


def _scene_loader():
    """sim/scripts/scene_loader.py; the one already imported wins (the scene server's own folder)."""
    if str(SIM_SCRIPTS) not in sys.path:
        sys.path.append(str(SIM_SCRIPTS))
    import scene_loader  # noqa: PLC0415  (it needs mujoco at import)
    return scene_loader


scene_loader = _scene_loader  # the public name, for the modules that build a world from the same scene files


class RgbdUnsupported(NotImplementedError):
    """This backend cannot give a colour + depth shot; the service answers 501."""


class AiworkerMujocoDriver(MujocoDriver):
    """`motion=False`: the background scene (cameras only), nothing can be commanded."""

    def __init__(self, declaration, scene=None, motion=True, realtime=None, stall_s=STALL_S):
        self.can_move = motion
        self.ready_pose = dict(declaration.poses.get('ready', {}))
        if not self.ready_pose:  # robot.yaml has no poses block: a robot_body that does not fill them from the profile would start at home
            raise DriverError('the declaration has no `ready` pose: the poses come from profile/ffw_bg2.yaml through robot_body '
                              '(branch ros-all / RB2); use a robot_body that fills poses from the profile')
        self._stall_s = stall_s
        self._seen = None  # (sim time, wall time it was first seen)
        self._depth_renderer = None  # made at the first RGB-D shot
        super().__init__(declaration, realtime=realtime, scene=scene)

    # ----- world -----
    def load(self, scene):
        """Compile a scene (a name in sim/scenes, or a path to an .xml file)."""
        loader = _scene_loader()
        path = Path(scene)
        if path.suffix != '.xml' or not path.is_absolute():
            path = loader.SCENE_DIR / (path.stem + '.xml')  # the folder the sim container mounts
        if not path.is_file():
            raise DriverError(f'unknown scene {scene!r}; have {loader.list_scenes()}')
        scene_sources(path)  # first: a missing asset is refused by name
        try:
            model = loader.compile_model(path, gravity_compensation=self.can_move)
        except ValueError as err:
            raise DriverError(f'cannot compile the scene {path}: {err}') from err
        with self._lock:
            self.model, self.scene_file = model, path
            self._close_depth_renderer()  # it renders the old model
            if self.physics.get('timestep'):
                self.model.opt.timestep = float(self.physics['timestep'])
            self.data = mujoco().MjData(self.model)
            self._bind()
            self.reset()

    def reset(self):
        """The declared home, then the ready pose the scenes are built around."""
        super().reset()
        with self._lock:
            for name, value in self.ready_pose.items():
                self.joints[name].place(self.data, value)
            mujoco().mj_forward(self.model, self.data)
            self.motion = Motion(self)  # no ramp may remember the home pose

    def manifest_sources(self):
        """{name: sha256} of the scene files as they are NOW, the loader and assets.lock; a missing one raises."""
        loader = Path(_scene_loader().__file__)
        lock = self.scene_file.parent.parent / 'assets.lock'  # which commit of the robot model the meshes are
        sources = scene_sources(self.scene_file)
        for name, path in (('scripts/' + loader.name, loader), ('assets.lock', lock)):
            if not path.is_file():
                raise DriverError(f'missing asset {path}')
            sources[name] = hashlib.sha256(path.read_bytes()).hexdigest()
        return sources

    def manifest(self):
        """The compiled model (cameras included) and the hash of what it came from."""
        sources = self.manifest_sources()
        cameras = self.declared.get('camera', {}).get('cameras')
        return {**model_manifest(self.model, cameras), 'sources': sources,
                'hash': scene_hash(self.scene_file, sources)}

    # ----- what is served -----
    def describe(self):
        info = super().describe()
        if self.can_move:
            return info
        cameras = {name: entry for name, entry in info.capabilities.items() if name == 'camera'}
        return DriverInfo(info.backend, info.mode, cameras, info.on_connection_loss)

    def state(self):
        """The measured state; ConnectionLost when the physics thread no longer advances."""
        state = super().state()
        if self.realtime:  # a stepped sim stands still between steps by design
            now = time.monotonic()
            if self._seen is None or state.t != self._seen[0]:
                self._seen = (state.t, now)
            elif now - self._seen[1] > self._stall_s:
                raise ConnectionLost('the physics is not stepping')
        return state

    # ----- colour + depth -----
    def rgbd(self, camera):
        """RgbdShot (aiworker_robot/mujoco_rgbd.py) of a declared camera; KeyError for an unknown one."""
        if self.device != 'mujoco':  # another engine draws the pictures: MuJoCo's would not be what it sees
            raise RgbdUnsupported('RGB-D (depth) is not supported by the %s backend' % self.device)
        spec = self.declared.get('camera', {}).get('cameras', {})[camera]
        self._alive()
        if self.faults.camera_lost_at is not None:
            raise ConnectionLost(f'camera {camera}: no frames')
        from aiworker_robot.mujoco_rgbd import RgbdRenderer  # noqa: PLC0415  (it needs mujoco at import)
        with self._lock:
            world = copy.copy(self.data)  # one instant: both pictures and the camera pose come from this copy
            if self._depth_renderer is None:
                self._depth_renderer = RgbdRenderer(self.model, self.base_name)
            renderer = self._depth_renderer
        try:  # outside the lock: rendering never holds the physics
            return renderer.shot(camera, int(spec['width']), int(spec['height']), world)
        except Exception as err:  # noqa: BLE001  (no GL context, a lost GPU, a render timeout)
            raise ConnectionLost(f'camera {camera}: cannot render: {type(err).__name__}') from err

    def _close_depth_renderer(self):
        if self._depth_renderer is not None:
            self._depth_renderer.close()
            self._depth_renderer = None

    def close(self):
        self._close_depth_renderer()  # first: closing Isaac ends the process
        super().close()

    # ----- extras the AI Worker's service adds to the core API -----
    def commands(self):
        """{joint: commanded target} of every declared joint and finger joint."""
        with self._lock:
            found = {name: joint.target(self.data) for name, joint in self.joints.items()}
            found.update({joint.name: joint.target(self.data) for joint, *_ in self.grippers.values()})
        return found

    def commanded_widths(self):
        """{gripper: opening in m its finger actuator is told to hold}."""
        with self._lock:
            return {name: (joint.target(self.data) - closed) / (opened - closed) * widest
                    for name, (joint, closed, opened, widest) in self.grippers.items()}

    def holding_joints(self, arm):
        """The declared joints below the arm that move its tool (the lift): a straight line needs them still."""
        joints = self.declared['joints']
        body = self.model.body(joints['tools'][arm]['link']).id
        above = []
        while body > 0:  # 0 is the world
            first, count = int(self.model.body_jntadr[body]), int(self.model.body_jntnum[body])
            above += [self.model.joint(first + i).name for i in range(count)]
            body = int(self.model.body_parentid[body])
        return tuple(name for name in above if name in self.joints and name not in joints['groups'][arm])

    # ----- the world behind the scene routes -----
    def camera_names(self):
        """The declared cameras, in the order of the model."""
        declared = self.declared.get('camera', {}).get('cameras', {})
        return [name for name in _scene_loader().camera_names(self.model) if name in declared]

    def items(self):
        """{name: {mass_kg, pos}} of the bodies a robot may pick up."""
        masses = _scene_loader().graspable_bodies(self.model)
        with self._lock:
            return {name: {'mass_kg': mass, 'pos': [float(v) for v in self.data.body(name).xpos]}
                    for name, mass in masses.items()}

    # ----- the Sim bar (aiworker_robot/sim_command.py, docs/sim_bar.md) -----
    def _free_bodies(self):
        """[(body id, qpos address, dof address)] of the bodies on a free joint: the things a hand can move."""
        free = mujoco().mjtJoint.mjJNT_FREE
        return [(int(self.model.jnt_bodyid[j]), int(self.model.jnt_qposadr[j]), int(self.model.jnt_dofadr[j]))
                for j in range(self.model.njnt) if self.model.jnt_type[j] == free]

    def object_poses(self):
        """[{body, pos, quat, start_pos, start_quat}] of every free body now and at the start (the model's qpos0)."""
        with self._lock:
            return [{'body': self.model.body(body).name,
                     'pos': [float(v) for v in self.data.qpos[adr:adr + 3]],
                     'quat': [float(v) for v in self.data.qpos[adr + 3:adr + 7]],  # w x y z
                     'start_pos': [float(v) for v in self.model.qpos0[adr:adr + 3]],
                     'start_quat': [float(v) for v in self.model.qpos0[adr + 3:adr + 7]]}
                    for body, adr, _ in self._free_bodies()]

    def restore_objects(self):
        """Every free body back at its start pose, at rest; the names of those put back. The robot is not touched."""
        with self._lock:  # the same lock as the physics step: no half-moved body is ever stepped
            names = []
            for body, adr, dof in self._free_bodies():
                self.data.qpos[adr:adr + 7] = self.model.qpos0[adr:adr + 7]  # the pose the scene file gave it
                self.data.qvel[dof:dof + 6] = 0.0  # no speed left from a fall or a throw
                names.append(self.model.body(body).name)
            mujoco().mj_forward(self.model, self.data)  # body poses (and contacts) of the new positions
            return names

    def restore_all(self):
        """The robot home (the ready pose, hands open: nothing held), every object at its start; the clock goes on."""
        with self._lock:
            clock = float(self.data.time)
            self.reset()  # also makes the objects start again (mj_resetData) and counts `resets` for the API
            self.data.time = clock  # the sim clock never goes back: stamps and ramps of other threads stay in order

    def robot_pose(self):
        """{pos: [x, y, z], yaw_deg} of the robot's root body in the world (it has no base: it stands where the scene put it)."""
        with self._lock:
            body = self.data.body(_scene_loader().ROBOT_ROOT_BODY)
            w, x, y, z = (float(v) for v in body.xquat)
            return {'pos': [float(v) for v in body.xpos],
                    'yaw_deg': math.degrees(math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z)))}


def build(declaration):
    """The driver factory of `driver: aiworker_robot.mujoco_driver:build`."""
    backend = declaration.backend
    return AiworkerMujocoDriver(declaration, scene=os.environ.get('SCENE') or (backend.scene if backend else None))
