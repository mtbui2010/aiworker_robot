#!/usr/bin/env python3
"""Minimal scene server: load a scene, step the simulation, serve HTTP on PORT.

  GET /health         -> {"ok": true, "scene": ..., "sim_time": ...}
  GET /scene          -> scene name, robot, camera names, graspable items with positions and masses
  GET /snapshot.png   -> PNG of a camera (?camera=overview|head_cam|wrist_l_cam|wrist_r_cam)
  POST /camera/<name> -> {"rgb": base64 JPEG, "width", "height"} (robot_agent's http camera connection); unknown name -> 404

The routes are served by robot_body's HttpDoor (docs/http_door.md); this file loads the scene, steps the physics
and adapts the scene to the door. robot_body must be importable: ROBOT_BODY_DIR=<a robot_body checkout> or PYTHONPATH.
Background scene only unless MOTION=1: then it also serves joint states, tool poses and moves (motion_provider.py), compensates
the robot's gravity and binds 127.0.0.1 (a non-loopback API_HOST is refused: these routes command the robot). Besides HTTP it publishes every camera as a ROS 2 sensor_msgs/Image topic
(camera_publisher.py, about 10 Hz) when rclpy is importable; without rclpy it serves HTTP only and logs one line. Usage:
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
MOTION = os.environ.get("MOTION") == "1"                   # joint states and moves; off = the background scene as before
HOST = os.environ.get("API_HOST") or ("127.0.0.1" if MOTION else "0.0.0.0")
FRAME_WIDTH, FRAME_HEIGHT = 640, 480                       # every snapshot and camera POST uses this size

# the one simulation shared by all requests; with motion the robot's own weight is compensated
model, data = scene_loader.load_scene(SCENE, gravity_compensation=True) if MOTION else scene_loader.load_scene(SCENE)
lock = threading.Lock()                                    # the physics thread and the door both touch `data`


def build_motion():
    """The motion provider of this simulation (facts from profile/<ROBOT>.yaml)."""
    sys.path.append(str(Path(__file__).resolve().parents[2]))   # the checkout; in the container PYTHONPATH has it
    import motion_provider
    from aiworker_robot import profile                     # its folder is next to the package, wherever that is
    return motion_provider.build_provider(model, data, profile.PROFILE_DIR / f"{ROBOT}.yaml")


motion = build_motion() if MOTION else None


def physics_loop():
    """Step the simulation at about real time (the model timestep is 2 ms)."""
    while True:
        with lock:
            if motion is None:
                scene_loader.step(model, data, 10)
            else:
                for _ in range(10):                        # the moves are commanded before every step
                    motion.tick(model.opt.timestep)
                    scene_loader.step(model, data, 1)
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
    return HttpDoor(SceneBackend(), SceneInfo(), lock=lock, host=host, port=port, motion=motion)


def ros_camera_frame_source():
    """Frames for the ROS camera topics: same size and pixels as SceneBackend.camera_frame, but one long-lived renderer.

    A new renderer per frame costs ~200 ms, which at 4 cameras x 10 Hz would stall the physics; only the ROS thread calls this."""
    renderer = scene_loader.CachedRenderer(model)

    def frame(name):
        rgb = renderer.render(data, name, FRAME_WIDTH, FRAME_HEIGHT)
        return RgbFrame(rgb.tobytes(), FRAME_WIDTH, FRAME_HEIGHT)
    return frame


def main():
    door = build_door()                                    # first: a refused address must stop the process
    threading.Thread(target=physics_loop, daemon=True).start()
    import camera_publisher  # lazy: the HTTP door must not depend on the ROS side
    backend = SceneBackend()
    camera_publisher.start_ros_cameras(ros_camera_frame_source(), lock, SceneInfo().camera_names(),
                                       log=lambda line: print(line, flush=True), sim_time=backend.sim_time)
    state = "on" if motion else "off"
    print(f"scene server ready: scene={SCENE} robot={ROBOT} port={door.port} motion={state}", flush=True)
    door.serve_forever()


if __name__ == "__main__":
    main()
