"""One RGB-D shot of a MuJoCo camera: colour, depth, intrinsics and pose from ONE copy of the world.

The conventions of what comes out are in aiworker_robot/skills/_rgbd.py, which turns it into points.
"""
import math
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import mujoco
import numpy

RENDER_TIMEOUT_S = 10.0  # as robot_body's camera renders
FAR_SHARE = 0.99  # a depth this close to the far clipping plane saw nothing (sky)


@dataclass(frozen=True)
class RgbdShot:
    camera: str
    width: int
    height: int
    rgb: bytes          # rgb8, row-major, top row first
    depth: bytes        # float32 little endian metres along the optical axis, same order; 0 = nothing there
    intrinsics: dict    # {'fx', 'fy', 'cx', 'cy'} in pixels
    pose: dict          # {'pos', 'rot'}: the camera in the base frame (x right, y down, z forward)
    t: float            # sim time of the copied world


def intrinsics_of(model, camera, width, height):
    """The pinhole model of a MuJoCo camera: square pixels, the vertical field of view gives the focal length."""
    focal = height / 2 / math.tan(math.radians(float(model.cam_fovy[camera])) / 2)
    return {'fx': focal, 'fy': focal, 'cx': (width - 1) / 2, 'cy': (height - 1) / 2}


def pose_of(data, camera, base):
    """The camera in the frame of body `base` (-1: the world), with optical axes."""
    position = data.cam_xpos[camera]
    turn = data.cam_xmat[camera].reshape(3, 3) @ numpy.diag([1.0, -1.0, -1.0])  # MuJoCo looks along -z, y up
    if base >= 0:
        to_base = data.xmat[base].reshape(3, 3).T
        position, turn = to_base @ (position - data.xpos[base]), to_base @ turn
    return {'pos': [float(v) for v in position], 'rot': [[float(v) for v in row] for row in turn]}


class RgbdRenderer:
    """Renders in its own thread (a GL context belongs to the thread that made it)."""

    def __init__(self, model, base_name):
        self.model = model
        self.base = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, base_name)  # -1: the world is the base
        self._thread = ThreadPoolExecutor(max_workers=1, thread_name_prefix='rgbd')
        self._renderers = {}  # (width, height) -> mujoco.Renderer, used by the render thread only

    def shot(self, camera, width, height, data):
        """The shot of `data`, which the caller must not change while this runs (pass a copy)."""
        return self._thread.submit(self._draw, camera, width, height, data).result(RENDER_TIMEOUT_S)

    def _draw(self, camera, width, height, data):
        if (width, height) not in self._renderers:
            self._renderers[(width, height)] = mujoco.Renderer(self.model, height=height, width=width)
        renderer = self._renderers[(width, height)]
        mujoco.mj_forward(self.model, data)  # body and camera poses of the copied positions
        renderer.update_scene(data, camera=camera)  # one scene for both pictures
        rgb = renderer.render().tobytes()
        renderer.enable_depth_rendering()
        try:
            depth = renderer.render().astype('<f4')
        finally:
            renderer.disable_depth_rendering()  # the renderer is reused for the next colour picture
        far = self.model.vis.map.zfar * self.model.stat.extent
        depth[depth >= FAR_SHARE * far] = 0.0
        index = self.model.camera(camera).id
        return RgbdShot(camera, width, height, rgb, depth.tobytes(), intrinsics_of(self.model, index, width, height),
                        pose_of(data, index, self.base), float(data.time))

    def close(self):
        """Free the GL contexts in their own thread."""
        def free():
            for renderer in self._renderers.values():
                renderer.close()
            self._renderers.clear()

        try:
            self._thread.submit(free).result(RENDER_TIMEOUT_S)
        except Exception:  # noqa: BLE001  (we are leaving anyway)
            pass
        self._thread.shutdown(wait=False)
