"""Cameras of a running episode -> one video per camera, plus joints, events and the judge's verdict on disk.

An episode folder: streams.npz (t, state 16, action 16, body 3, bottle 3, stage), <stream>.mp4 per camera at 15 fps,
meta.json (names, seed, scene, switches, verdict, stage times). Images are stored as video only.
"""
import json
from pathlib import Path

import imageio_ffmpeg
import mujoco
import numpy as np

from handover import gl
from handover.episode import BODY_JOINTS, RECORD_HZ
from handover.realism import ROBOT_CAMERAS, ImagePipeline
from handover.state import SceneState
from handover.world import STATE_NAMES, use_camera_pictures, view_option

STREAMS = {"head_cam": "head", "wrist_l_cam": "wrist_l", "wrist_r_cam": "wrist_r", "overview": "overview"}


class VideoWriter:
    def __init__(self, path, size, fps=RECORD_HZ, crf=23):
        self.writer = imageio_ffmpeg.write_frames(str(path), size, fps=fps, codec="libx264", quality=None, macro_block_size=1,
                                                  output_params=["-crf", str(crf), "-preset", "veryfast"])
        self.writer.send(None)

    def add(self, frame):
        self.writer.send(np.ascontiguousarray(frame))

    def close(self):
        self.writer.close()


class Cameras:
    """Renderers of one model, one per image size; checks once that the render is on the CPU."""

    def __init__(self, model, config):
        self.model, self.sizes = model, {n: tuple(c["size"]) for n, c in config["cameras"].items()}
        self.renderers, self.renderer_name = {}, None

    def render(self, data, camera):
        size = self.sizes[camera]
        if size not in self.renderers:
            self.renderers[size] = mujoco.Renderer(self.model, height=size[1], width=size[0])
            name = gl.renderer_name()
            gl.check(name)
            self.renderer_name = name
        renderer = self.renderers[size]
        use_camera_pictures(self.model, camera)
        renderer.update_scene(data, camera=camera, scene_option=view_option(camera))
        return renderer.render()

    def close(self):
        for renderer in self.renderers.values():
            renderer.close()
        self.renderers, self.renderer_name = {}, None


class Recorder:
    """on_sample callback of Episode.run: renders every camera and appends to the videos."""

    def __init__(self, folder, episode, config, gains, values, seed, cameras=tuple(STREAMS)):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.cameras = Cameras(episode.model, config)
        self.pipes = {c: ImagePipeline(config["look"][c], (gains or {}).get(c), values, c, seed)
                      for c in cameras if c in ROBOT_CAMERAS}
        self.writers = {c: VideoWriter(self.folder / f"{STREAMS[c]}.mp4", self.cameras.sizes[c],
                                       crf=18 if c in ROBOT_CAMERAS else 26) for c in cameras}  # training frames: near lossless
        self.state = SceneState(episode.model, config, values)

    def __call__(self, episode):
        for camera, writer in self.writers.items():
            frame = self.cameras.render(episode.data, camera)
            writer.add(self.pipes[camera](frame) if camera in self.pipes else frame)
        self.state(episode)

    def close(self):
        for writer in self.writers.values():
            writer.close()
        self.cameras.close()
        self.state.save(self.folder)


def save(folder, episode, verdict, **info):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(folder / "streams.npz", **episode.arrays())
    meta = {"format": "handover.sim/1", "fps": RECORD_HZ, "robot": "ffw_sg2", "prompt": "bin the green bottle",
            "joint_names": STATE_NAMES, "body_joints": BODY_JOINTS, "camera_rotate": {"wrist_l": "270", "wrist_r": "270"},
            "bottle_xy": episode.bottle_xy, "box_pose": episode.box_pose, "table_height_m": episode.table_z,
            "stages": episode.stages, "verdict": verdict, **info}
    (folder / "meta.json").write_text(json.dumps(meta, indent=1))
    return meta
