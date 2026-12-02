#!/usr/bin/env python3
"""Minimal scene server: load a scene, step the simulation, serve HTTP on PORT.

  GET /health         -> {"ok": true, "scene": ..., "sim_time": ...}
  GET /scene          -> scene name, robot, camera names, graspable items with positions and masses
  GET /snapshot.png   -> PNG of a camera (?camera=overview|head_cam|wrist_l_cam|wrist_r_cam)
  POST /camera/<name> -> {"rgb": base64 JPEG, "width", "height"} (robot_agent's http camera connection); unknown name -> 404

The routes are served by robot_body's HttpDoor (docs/http_door.md); this file loads the scene, steps the physics
and adapts the scene to the door. robot_body must be importable: ROBOT_BODY_DIR=<a robot_body checkout> or PYTHONPATH.
Background scene only: there is NO ROS bridge yet (no joint states, no commands). Usage:
  SCENE=workbench_pick_place ROBOT=ffw_bg2 PORT=9011 python scene_server.py
"""
import os
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # import scene_loader from this folder
if os.environ.get("ROBOT_BODY_DIR"):                       # a robot_body checkout that is not installed
    sys.path.insert(1, os.environ["ROBOT_BODY_DIR"])
os.environ.setdefault("MUJOCO_GL", "egl")                  # headless GL; set before mujoco is imported

import scene_loader  # noqa: E402
from robot_body.backend.mujoco import RgbFrame  # noqa: E402  (frame = width, height, rgb8 bytes)
from robot_body.door import HttpDoor  # noqa: E402

SCENE = os.environ.get("SCENE", "workbench_pick_place")
ROBOT = os.environ.get("ROBOT", "ffw_bg2")
PORT = int(os.environ.get("PORT", "9011"))
HOST = os.environ.get("API_HOST", "0.0.0.0")
FRAME_WIDTH, FRAME_HEIGHT = 640, 480                       # every snapshot and camera POST uses this size

model, data = scene_loader.load_scene(SCENE)               # the one simulation shared by all requests
lock = threading.Lock()                                    # the physics thread and the door both touch `data`


def physics_loop():
    """Step the simulation at about real time (the model timestep is 2 ms)."""
    while True:
        with lock:
            scene_loader.step(model, data, 10)
        time.sleep(10 * model.opt.timestep)


class SceneBackend:
    """What the door reads from the simulation: its clock and rendered camera frames."""

    def sim_time(self):
        return float(data.time)

    def camera_frame(self, name):
        rgb = scene_loader.render(model, data, name, FRAME_WIDTH, FRAME_HEIGHT)
        return RgbFrame(rgb.tobytes(), FRAME_WIDTH, FRAME_HEIGHT)   # H*W*3 uint8, as the door expects


class SceneInfo:
    """The world content behind the door: name, robot, camera names and the graspable items."""

    name = SCENE
    robot = ROBOT

    def camera_names(self):
        return scene_loader.camera_names(model)

    def items(self):
        return {name: {"mass_kg": mass, "pos": data.body(name).xpos}
                for name, mass in scene_loader.graspable_bodies(model).items()}


def build_door(host=HOST, port=PORT):
    """The HttpDoor over this scene; it takes the same lock as the physics thread."""
    return HttpDoor(SceneBackend(), SceneInfo(), lock=lock, host=host, port=port)


def main():
    threading.Thread(target=physics_loop, daemon=True).start()
    door = build_door()
    print(f"scene server ready: scene={SCENE} robot={ROBOT} port={door.port} (no ROS bridge)", flush=True)
    door.serve_forever()


if __name__ == "__main__":
    main()
