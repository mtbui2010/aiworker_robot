#!/usr/bin/env python3
"""The robot service of the sim: one scene in MuJoCo behind the unified robot API, served over HTTP on PORT.

  Unified API (robot_body docs/contract.md): GET /health, /capabilities, /state, /camera/<name>.png, /map,
    POST /command, /cancel, /estop, /estop/clear
  Colour + depth + camera model of one instant: GET /rgbd?camera= (MuJoCo only; docs/api.md)
  Kept routes (aiworker_robot/service.py): GET /scene, GET /snapshot.png?camera=, POST /camera/<name>;
    with MOTION=1 also GET /joint_states, /tool_pose, POST /move_joints, /move_cartesian (motion_provider.py),
    and POST /sim/command {"cmd": "state" | "reset"} for the Map tab's Sim bar (docs/sim_bar.md)

robot.yaml (variant ROBOT) declares what the robot can do; robot_body must be importable
(ROBOT_BODY_DIR=<a robot_body checkout> or PYTHONPATH). Background scene only unless MOTION=1: then the robot can
be commanded and its own weight is compensated. It serves 127.0.0.1 unless API_HOST gives another address, which is
refused with MOTION=1.
Besides HTTP it publishes every camera as a ROS 2 sensor_msgs/Image topic (camera_publisher.py, about 10 Hz) when
rclpy is importable; without rclpy it serves HTTP only and logs one line. Usage:
  SCENE=workbench_pick_place ROBOT=ffw_bg2 PORT=9011 python scene_server.py
BACKEND=issac serves the same routes with Isaac physics and pictures (aiworker_robot/isaac_driver.py; issac_venv):
the main thread then steps the engine and HTTP is served beside it.
"""
import logging
import os
import signal
import sys
import threading
import traceback
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))                           # import the sibling modules from this folder
if os.environ.get("ROBOT_BODY_DIR"):                       # a robot_body checkout that is not installed
    sys.path.insert(1, os.environ["ROBOT_BODY_DIR"])
sys.path.append(str(SCRIPTS.parents[1]))                   # the checkout; in the container PYTHONPATH has it
os.environ.setdefault("MUJOCO_GL", "egl")                  # headless GL; set before mujoco is imported

import motion_provider  # noqa: E402

SCENE = os.environ.get("SCENE", "workbench_pick_place")
BACKEND = os.environ.get("BACKEND") or "mujoco"             # robot.yaml backends: mujoco | issac
ROBOT = os.environ.get("ROBOT", "ffw_bg2")
PORT = int(os.environ.get("PORT", "9011"))
MOTION = os.environ.get("MOTION") == "1"                   # the robot can be commanded; off = background scene
HOST = os.environ.get("API_HOST") or "127.0.0.1"           # the network only when a host is given


def declaration():
    """robot.yaml of this checkout for variant ROBOT; a skeleton variant is refused."""
    from robot_body.unified.declaration import load_declaration

    import aiworker_robot  # its folder is next to robot.yaml, wherever that is
    found = load_declaration(Path(aiworker_robot.__file__).resolve().parents[1] / "robot.yaml", ROBOT, BACKEND)
    found.require_supported()
    return found


def build_driver():
    """The simulation (the tests put a stub robot in its place)."""
    from aiworker_robot.scene_manifest import refresh
    if BACKEND == "issac":                                 # builds the stage and checks it against the model
        from aiworker_robot import isaac_driver
        driver = isaac_driver.build(declaration(), scene=SCENE, motion=MOTION)
    else:
        from aiworker_robot.mujoco_driver import AiworkerMujocoDriver
        driver = AiworkerMujocoDriver(declaration(), scene=SCENE, motion=MOTION)
    try:
        print(refresh(driver, manifest_folder())[1], flush=True)  # rebuilt when the scene or an asset changed
    except Exception:
        driver.close()
        raise
    return driver


def manifest_folder():
    """sim/out/manifest (git-ignored; /sim is writable in the container), or SCENE_MANIFEST_DIR."""
    return Path(os.environ.get("SCENE_MANIFEST_DIR") or SCRIPTS.parent / "out" / "manifest")


def build_door(host=HOST, port=PORT):
    """The HTTP service over the simulation; `door.api` and `door.world` are what it serves."""
    from robot_body.unified.driver import check_driver

    from aiworker_robot.service import AiworkerAPI, AiworkerService, SceneWorld
    driver = build_driver()
    try:
        problems = check_driver(driver)
        if problems:
            raise ValueError("; ".join(problems))
        api = AiworkerAPI(declaration(), driver)
        motion = motion_provider.MotionProvider(api) if MOTION else None
        return AiworkerService(api, SceneWorld(driver, SCENE, ROBOT), motion, host, port, sim_commands(api, driver))
    except Exception as err:
        failed(driver, err)
        driver.close()  # nothing half-started: the physics thread ends with the refusal
        raise


def sim_commands(api, driver):
    """POST /sim/command (the Map tab's Sim bar) of a robot that can be commanded; None otherwise (a reset moves the world)."""
    if not MOTION:
        return None
    from aiworker_robot.configs import tasks
    from aiworker_robot.sim_command import SimCommands
    spots = tasks.ENV if SCENE == tasks.ENV_SCENE else {}  # the declared places belong to that scene only
    return SimCommands(api, driver, SCENE, list(spots))


def keep_latch(api):
    """robot_body's saved e-stop latch: a restarted server is still stopped until a person clears it."""
    from robot_body.unified import latch

    import aiworker_robot  # its folder is next to robot.yaml, wherever that is
    latch.keep(api, Path(aiworker_robot.__file__).resolve().parents[1])


def failed(driver, err):
    """Say why and mark the failure, BEFORE the close: closing Isaac ends the process with the driver's exit code."""
    print('FAILED scene server: %s' % err, flush=True)
    driver.exit_code = 1


def serve(door, stop):
    """Serve until stopped. An engine with its own loop (Isaac) keeps this thread; HTTP then runs beside it."""
    spin = getattr(door.api.driver, "spin", None)
    if spin is None:
        door.serve_forever()
    else:
        door.start()
        spin(stop)                                         # returns once `stop` is set


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")  # one line per command
    door = build_door()                                    # first: a refused address must stop the process
    keep_latch(door.api)                                   # before the first request is served
    import camera_publisher  # lazy: the HTTP service must not depend on the ROS side
    world = door.world
    camera_publisher.start_ros_cameras(world.frame, threading.Lock(), world.driver.camera_names(),
                                       log=lambda line: print(line, flush=True), sim_time=world.sim_time)

    stop, engine_loop = threading.Event(), getattr(door.api.driver, "spin", None) is not None

    def leave(signum, frame):  # SIGTERM (run_scene.sh stop) ends like Ctrl-C: the robot is stopped first
        if not engine_loop:
            raise KeyboardInterrupt
        stop.set()                                         # never raise inside the engine's own calls

    # installed after the engine has started, which may set its own handlers
    signal.signal(signal.SIGTERM, leave)
    if engine_loop:
        signal.signal(signal.SIGINT, leave)
    state = "on" if MOTION else "off"
    print(f"scene server ready: scene={SCENE} robot={ROBOT} port={door.port} motion={state}", flush=True)
    try:
        serve(door, stop)
    except KeyboardInterrupt:
        pass
    except Exception as err:
        traceback.print_exc()                              # Isaac would end the process before Python prints it
        failed(door.api.driver, err)
        raise
    finally:
        door.close()
        door.api.close()


if __name__ == "__main__":
    main()
