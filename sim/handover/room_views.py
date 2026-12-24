"""Calibrated views of the real demos: each chosen frame with the camera pose forward kinematics gives it.

A view is (pose, focal, picture, mask of what is not the room: the robot's own arms and the held bottle). Poses come from
the recorded joints on the sim model, so measuring and texturing the room use exactly the cameras the sim renders with.
"""
import cv2
import mujoco
import numpy as np

from handover import replay
from handover.world import BOTTLE, BOX, view_option

STREAM = {"head_cam": "head", "wrist_l_cam": "wrist_l", "wrist_r_cam": "wrist_r"}
STILL_WINDOW_S = 0.15  # joints must hold still around a frame: camera and joint clocks are not exactly in step
ROBOT_PREFIXES = ("arm_", "gripper_", "head_", "pad_")
MASK_GROW_PX = 11  # grows the rendered robot so its outline and the recorder's blur are covered


class View:
    """One real frame and the pinhole camera that took it (OpenCV axes: x right, y down, z forward)."""

    def __init__(self, camera, episode, index, t, pos, rot, focal, size, path=None, image=None, mask=None):
        self.camera, self.episode, self.index, self.t = camera, episode, index, t
        self.pos, self.rot, self.focal, self.size = np.asarray(pos, float), np.asarray(rot, float), float(focal), tuple(size)
        self.path, self._image, self.mask = path, image, mask

    @property
    def image(self):
        return self._image if self._image is not None else cv2.imread(str(self.path))

    @property
    def matrix(self):
        width, height = self.size
        return np.array([[self.focal, 0, width / 2], [0, self.focal, height / 2], [0, 0, 1.0]])

    def project(self, points):
        """(pixels, depth) of world points (..., 3); pixel centres at whole numbers, depth <= 0 is behind."""
        local = (np.asarray(points) - self.pos) @ self.rot
        depth = local[..., 2]
        safe = np.where(np.abs(depth) > 1e-6, depth, 1e-6)
        width, height = self.size
        pixels = local[..., :2] / safe[..., None] * self.focal + [width / 2 - 0.5, height / 2 - 0.5]
        return pixels, depth

    def rays(self, pixels):
        """Unit world directions through pixels (n, 2)."""
        width, height = self.size
        local = np.c_[(np.asarray(pixels) - [width / 2 - 0.5, height / 2 - 0.5]) / self.focal, np.ones(len(pixels))]
        world = local @ self.rot.T
        return world / np.linalg.norm(world, axis=1, keepdims=True)


class Rig:
    """The sim robot posed from recorded joints: gives camera poses and robot masks of any demo instant."""

    def __init__(self, model, config):
        self.model, self.config = model, config
        model.vis.quality.offsamples = 0  # smoothed edges would blend two geom ids into a third
        self.data = mujoco.MjData(model)
        self.renderers = {}
        names = [(model.geom(g).name, model.body(model.geom_bodyid[g]).name) for g in range(model.ngeom)]
        self.robot = [g for g, pair in enumerate(names) if any(n.startswith(p) for n in pair for p in ROBOT_PREFIXES)]
        self.held = [g for g, pair in enumerate(names) if pair[1] in (BOTTLE, BOX)]

    def pose(self, demo, t, camera):
        """(position, rotation in OpenCV axes) of a camera at t."""
        replay.set_robot(self.model, self.data, *demo.at(t))
        mujoco.mj_camlight(self.model, self.data)
        cam = self.model.camera(camera).id
        return self.data.cam_xpos[cam].copy(), self.data.cam_xmat[cam].reshape(3, 3) @ np.diag([1.0, -1.0, -1.0])

    def segment(self, demo, t, camera, held=None, box=None):
        """Which geom each pixel shows at t (-1: none); box and bottle are out of the way unless `box` (position,
        quaternion) or `held` puts them somewhere."""
        replay.set_robot(self.model, self.data, *demo.at(t))
        self._park(BOX, *(box or ([8.0, 8.0, 0.2],)))
        self._park(BOTTLE, *(held or ([8.0, -8.0, 0.2],)))
        mujoco.mj_forward(self.model, self.data)
        width, height = self.config["cameras"][camera]["size"]
        if (width, height) not in self.renderers:
            renderer = mujoco.Renderer(self.model, height=height, width=width)
            renderer.enable_segmentation_rendering()
            self.renderers[width, height] = renderer
        renderer = self.renderers[width, height]
        renderer.update_scene(self.data, camera=camera, scene_option=view_option(camera))
        seg = renderer.render()
        return np.where(seg[..., 1] == int(mujoco.mjtObj.mjOBJ_GEOM), seg[..., 0], -1)

    def robot_mask(self, demo, t, camera, held=None):
        """True where the robot (and, with `held`, the bottle at that (position, quaternion)) covers the picture."""
        hidden = self.robot + (self.held if held else [])
        mask = np.isin(self.segment(demo, t, camera, held), hidden)
        return cv2.dilate(mask.astype(np.uint8), np.ones((MASK_GROW_PX, MASK_GROW_PX), np.uint8)) > 0

    def _park(self, body, pos, quat=(1, 0, 0, 0)):
        adr = self.model.joint(self.model.body(body).jntadr[0]).qposadr[0]
        self.data.qpos[adr:adr + 3], self.data.qpos[adr + 3:adr + 7] = pos, quat

    def close(self):
        for renderer in self.renderers.values():
            renderer.close()
        self.renderers = {}


def joint_speed(demo, t):
    """Largest arm-joint change over a short window around t (rad)."""
    before, after = demo.at(max(t - STILL_WINDOW_S, 0))[0], demo.at(t + STILL_WINDOW_S)[0]
    arms = [i for i in range(16) if i % 8 != 7]
    return float(np.abs(after[arms] - before[arms]).max())


def bottle_blob(image):
    """Mask of the green bottle (with its cap and neck) by colour, grown generously."""
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    green = cv2.inRange(hsv, (65, 120, 25), (100, 255, 255))
    count, labels, stats, _ = cv2.connectedComponentsWithStats(green)
    mask = np.zeros(green.shape, np.uint8)
    for k in range(1, count):
        if stats[k, cv2.CC_STAT_AREA] > 150:
            x, y, w, h = stats[k, :4]
            grow = int(0.45 * max(w, h))  # the cap and neck stick out past the sleeve
            cv2.rectangle(mask, (x - 8, y - 8), (x + w + 8, y + h + 8), 1, -1)
            cv2.drawContours(mask, [cv2.convexHull(np.argwhere(labels == k)[:, ::-1])], -1, 1, grow)
    return mask > 0


def select(rig, demo, episode, camera, step, max_speed, apart_m, apart_deg, chosen):
    """Frames of one demo and wrist camera where the arm is still and the view is new against `chosen`."""
    out = []
    times = demo.frame_t[STREAM[camera]]
    for index in range(0, len(times), step):
        t = float(times[index])
        if joint_speed(demo, t) > max_speed:
            continue
        pos, rot = rig.pose(demo, t, camera)
        limit = np.cos(np.radians(apart_deg))
        if any(v.camera == camera and np.linalg.norm(v.pos - pos) < apart_m and v.rot[:, 2] @ rot[:, 2] > limit
               for v in chosen + out):
            continue
        cam = rig.config["cameras"][camera]
        out.append(View(camera, episode, index, t, pos, rot, cam["focal_px"], cam["size"],
                        path=demo.folder / STREAM[camera] / f"{index:06d}.jpg"))
    return out


def collect(rig, root, episodes, head_episodes=None, step=10, max_speed=0.03, apart_m=0.07, apart_deg=7.0):
    """Views of the wrist cameras over `episodes`, plus one head view (median of the demos' first frames)."""
    views = []
    for episode in episodes:
        demo = replay.Demo(root / episode)
        for camera in ("wrist_l_cam", "wrist_r_cam"):
            views += select(rig, demo, episode, camera, step, max_speed, apart_m, apart_deg, views)
    for view in views:
        demo = replay.Demo(root / view.episode)
        view.mask = rig.robot_mask(demo, view.t, view.camera) | bottle_blob(view.image)
    views.append(head_view(rig, root, head_episodes or episodes))
    return views


def head_view(rig, root, episodes):
    """The static head camera: per-pixel median of the first frames, so bottle and box drop out."""
    demos = [replay.Demo(root / e) for e in episodes]
    frames = np.stack([cv2.imread(str(d.folder / "head" / "000000.jpg")) for d in demos])
    pos, rot = rig.pose(demos[0], 0.0, "head_cam")
    cam = rig.config["cameras"]["head_cam"]
    return View("head_cam", "median", 0, 0.0, pos, rot, cam["focal_px"], cam["size"],
                image=np.median(frames, axis=0).astype(np.uint8), mask=rig.robot_mask(demos[0], 0.0, "head_cam"))
