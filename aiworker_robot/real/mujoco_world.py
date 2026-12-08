"""MujocoWorld: the compiled MuJoCo scene behind MujocoLink, and what the scene routes of the service read from it.

It reuses the sim's own pieces: sim/scripts/scene_loader.py compiles the scene (welds the SG2's swerve base as a mocap body
that MujocoLink moves for a base command, adds the
head and wrist cameras, cancels the robot's own weight), robot_body's RgbdRenderer draws the pictures. It has no thread
of its own: MujocoLink steps `data` under `lock`, and a picture is taken from a COPY of `data`, so rendering never
holds the physics. It offers what SceneWorld (aiworker_robot/service.py) asks of a driver: items, camera_names, frame,
rgbd, now and base_name.

mujoco and the robot model are needed: import this module only for a sim link.
"""
import copy
import os
import threading
from pathlib import Path

os.environ.setdefault('MUJOCO_GL', 'egl')  # headless rendering; set before mujoco is imported

import mujoco  # noqa: E402

from robot_body.unified.capabilities.camera import CameraFrame  # noqa: E402
from robot_body.unified.mujoco.rgbd import RgbdRenderer  # noqa: E402

from ..mujoco_driver import scene_loader  # noqa: E402

DEFAULT_SCENE = 'sg2/workbench_pick_place'  # a scene of sim/scenes/sg2/: the SG2 on the bench of the BG2 workbench scene
BASE_NAME = 'base_link'  # the frame the pose of a camera is given in (the SG2's base body)
CAMERA_SIZE = (640, 480)  # width, height of every picture: the size robot.yaml declares for the sim cameras


class MujocoWorld:
    """`ready` is the pose the robot starts in: {joint: value} from the profile (the lift in m, the others in rad)."""

    def __init__(self, scene, ready, camera_size=CAMERA_SIZE):
        self.name = Path(scene).name  # the scene's name without its folder: the bench of both robots is `workbench_pick_place`
        # `scene` is a file of sim/scenes without .xml (also in a folder: sg2/...). The pose is passed on purpose: the
        # loader's default is the BG2's, not this robot's. FileNotFoundError (naming the scenes there are) for an unknown one
        self.model, self.data = scene_loader().load_scene(scene, pose=dict(ready), gravity_compensation=True)
        self.lock = threading.RLock()  # guards `data`: the physics step and every read of it
        self.camera_size = camera_size
        self.base_name = BASE_NAME
        self._renderer = None  # made at the first picture (it owns a GL context and a thread)

    # ----- the physics, driven by MujocoLink -----
    def step(self, count=1):
        """Advance the simulation by `count` steps."""
        with self.lock:
            for _ in range(count):
                mujoco.mj_step(self.model, self.data)

    def now(self):
        """Seconds of simulated time."""
        with self.lock:
            return float(self.data.time)

    # ----- what the scene routes read -----
    def camera_names(self):
        """The cameras of the model: the robot's three and the scene's overview."""
        return scene_loader().camera_names(self.model)

    def items(self):
        """{name: {mass_kg, pos}} of the bodies a robot may pick up (the ground truth of the scene)."""
        masses = scene_loader().graspable_bodies(self.model)
        with self.lock:
            return {name: {'mass_kg': mass, 'pos': [float(v) for v in self.data.body(name).xpos]}
                    for name, mass in masses.items()}

    def frame(self, camera):
        """The CameraFrame (rgb8) of one camera now; KeyError for a camera the scene does not have."""
        shot = self.rgbd(camera)
        return CameraFrame(camera, shot.width, shot.height, 'rgb8', shot.rgb, shot.t)

    def rgbd(self, camera):
        """The RgbdShot (colour, depth, camera model, pose) of one instant; KeyError for an unknown camera."""
        if camera not in self.camera_names():
            raise KeyError(camera)
        with self.lock:
            world = copy.copy(self.data)  # one instant: the picture and the camera pose come from this copy
            if self._renderer is None:
                self._renderer = RgbdRenderer(self.model, self.base_name)
            renderer = self._renderer
        return renderer.shot(camera, self.camera_size[0], self.camera_size[1], world)  # outside the lock

    def close(self):
        """Free the renderer's GL context; calling it twice is fine."""
        with self.lock:
            renderer, self._renderer = self._renderer, None
        if renderer is not None:
            renderer.close()
