"""The AI Worker in Isaac: its MuJoCo driver (commands, kinematics, items, state) on robot_body's Isaac engine.

robot_body.unified.isaac builds the stage from the compiled MuJoCo model and refuses to serve when the stage
differs from it (parity.json). Nothing of the scene, the objects or the cameras is defined here.
The caller must run `driver.spin(stop_event)` on the thread that built the driver (scene_server.serve does).
ISSAC_OUT=<folder> is where parity.json, perf.json and the textures of the run are written.
"""
import os
from pathlib import Path

from robot_body.unified.isaac.driver import isaac_class, start_isaac

from aiworker_robot.mujoco_driver import AiworkerMujocoDriver


def build(declaration, scene=None, motion=True, world_factory=None):
    """The driver factory of `driver: aiworker_robot.isaac_driver:build` (SCENE=<name> picks the scene).

    `world_factory` is for tests: they stand a fake engine in for Isaac."""
    # the same scene choice as the MuJoCo driver
    scene = scene or os.environ.get('SCENE') or declaration.backend.scene
    driver = isaac_class(AiworkerMujocoDriver)(declaration, scene=scene, motion=motion)
    if os.environ.get('ISSAC_OUT'):  # the evidence files of this run
        driver.out = Path(os.environ['ISSAC_OUT'])
    return start_isaac(driver, world_factory)
